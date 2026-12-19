"""Read-only proposal validation. Re-evaluate at submission and approval under a profile lock."""

from django.db.models import OuterRef, Subquery
from rest_framework import serializers
from rest_framework.permissions import BasePermission

from apps.accounts.permissions import has_code
from apps.organization.models import Department, EmployeeProfile

from .models import EmploymentRecord, Position
from .serializers import HireDepartmentOptionSerializer, HirePositionOptionSerializer
from .services import employment_as_of


class CanPreviewEmployment(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return (
            user.is_authenticated and user.is_active
            and has_code(user, "people.view_records")
            and has_code(user, "people.edit_records")
        )


class EmploymentProposalSerializer(serializers.Serializer):
    effective_from = serializers.DateField()
    base_record_id = serializers.IntegerField(min_value=1, max_value=9223372036854775807, required=False)
    department = serializers.IntegerField(min_value=1, max_value=9223372036854775807, required=False)
    position = serializers.IntegerField(min_value=1, max_value=9223372036854775807, required=False)
    supervisor = serializers.IntegerField(min_value=1, max_value=9223372036854775807, required=False, allow_null=True)
    employment_type = serializers.ChoiceField(choices=EmployeeProfile.EmploymentType.choices, required=False)

    def to_internal_value(self, data):
        if not isinstance(data, dict) or set(data) - set(self.fields):
            raise serializers.ValidationError({"detail": "Unexpected employment change fields."})
        return super().to_internal_value(data)


class EmploymentSnapshotSerializer(serializers.Serializer):
    department = serializers.IntegerField(allow_null=True)
    department_name = serializers.CharField()
    position = serializers.IntegerField(allow_null=True)
    job_title = serializers.CharField()
    supervisor = serializers.IntegerField(allow_null=True)
    supervisor_name = serializers.CharField()
    employment_type = serializers.CharField()
    status = serializers.CharField()


class EmploymentPreviewSerializer(serializers.Serializer):
    effective_from = serializers.DateField()
    base_record_id = serializers.IntegerField()
    before = EmploymentSnapshotSerializer()
    after = EmploymentSnapshotSerializer()
    changed_fields = serializers.ListField(child=serializers.CharField())
    warnings = serializers.ListField(child=serializers.CharField())
    next_record_on = serializers.DateField(allow_null=True)


def _snapshot(department, position, supervisor, employment_type, status, fallback):
    return {
        "department": department.pk if department else None,
        "department_name": department.name if department else "",
        "position": position.pk if position else None,
        "job_title": position.title if position else fallback,
        "supervisor": supervisor.pk if supervisor else None,
        "supervisor_name": supervisor.full_name if supervisor else "",
        "employment_type": employment_type,
        "status": status,
    }


def _supervisor(employee, user_id, day):
    if user_id is None:
        return None
    seen = {employee.user_id}
    selected = None
    while user_id is not None:
        if user_id in seen:
            raise serializers.ValidationError({"supervisor": "This reporting line would contain a cycle."})
        seen.add(user_id)
        profile = EmployeeProfile.objects.select_related("user").filter(user_id=user_id).first()
        if not profile or not profile.user.is_active:
            raise serializers.ValidationError({"supervisor": "The reporting line includes an unavailable account."})
        record = employment_as_of(profile, day)
        if (not record or record.status == EmployeeProfile.EmploymentStatus.TERMINATED
                or (profile.date_hired and profile.date_hired > day)
                or (profile.date_ended and profile.date_ended <= day)):
            raise serializers.ValidationError({"supervisor": "Check reporting line employment on this date."})
        if selected is None:
            selected = profile.user
        user_id = record.supervisor_id
    return selected


def preview_employment(employee, proposal):
    day = proposal["effective_from"]
    base = employment_as_of(employee, day)
    if not base or (employee.date_hired and day < employee.date_hired):
        raise serializers.ValidationError({"effective_from": "No employment is effective on this date."})
    if base.status == EmployeeProfile.EmploymentStatus.TERMINATED or (employee.date_ended and day >= employee.date_ended):
        raise serializers.ValidationError({"effective_from": "Employment has ended on this date."})
    if proposal.get("base_record_id", base.pk) != base.pk:
        raise serializers.ValidationError({"base_record_id": "Employment changed. Refresh the comparison."})

    department = base.department
    if "department" in proposal:
        department = Department.objects.filter(pk=proposal["department"]).first()
        if not department:
            raise serializers.ValidationError({"department": "Choose an existing department."})
    position = base.position
    if "position" in proposal:
        position = Position.objects.filter(pk=proposal["position"], is_active=True).first()
        if not position:
            raise serializers.ValidationError({"position": "Choose an active position."})
    if position and position.department_id and position.department_id != getattr(department, "pk", None):
        raise serializers.ValidationError({"position": "Choose a position in the proposed department."})

    supervisor = base.supervisor
    if "supervisor" in proposal:
        supervisor = _supervisor(employee, proposal["supervisor"], day)
    before = _snapshot(base.department, base.position, base.supervisor, base.employment_type, base.status, employee.job_title)
    after = _snapshot(
        department, position, supervisor, proposal.get("employment_type", base.employment_type),
        base.status, employee.job_title,
    )
    changed = [key for key in ("department", "position", "supervisor", "employment_type") if before[key] != after[key]]
    if not changed:
        raise serializers.ValidationError({"detail": "Choose at least one change."})
    following = employee.employment_records.filter(effective_from__gt=day).order_by("effective_from").first()
    warnings = []
    if not base.position_id:
        warnings.append("No linked position. The displayed title comes from the current profile, not historical data.")
    if not position:
        warnings.append("The proposed assignment has no linked position.")
    if following:
        warnings.append("A later record will supersede this proposal. Review the timeline before submission.")
    return {
        "effective_from": day, "base_record_id": base.pk, "before": before, "after": after,
        "changed_fields": changed, "warnings": warnings,
        "next_record_on": following.effective_from if following else None,
    }


class SupervisorOption(serializers.Serializer):
    id = serializers.IntegerField(source="user_id")
    name = serializers.SerializerMethodField()
    employee_id = serializers.CharField()

    def get_name(self, obj) -> str:
        return f"{obj.user.first_name} {obj.user.last_name}".strip()


class EmploymentOptionsSerializer(serializers.Serializer):
    effective_from = serializers.DateField()
    departments = HireDepartmentOptionSerializer(many=True)
    positions = HirePositionOptionSerializer(many=True)
    supervisors = SupervisorOption(many=True)
    employment_types = serializers.DictField(child=serializers.CharField())


def employment_options(employee, day, profiles):
    # The preview still validates the complete reporting chain.
    latest = EmploymentRecord.objects.filter(
        employee_id=OuterRef("pk"), effective_from__lte=day,
    ).order_by("-effective_from", "-pk")
    supervisors = (
        profiles.filter(user__is_active=True)
        .exclude(user_id=employee.user_id)
        .exclude(date_hired__gt=day)
        .exclude(date_ended__lte=day)
        .alias(day_status=Subquery(latest.values("status")[:1]))
        .filter(day_status__isnull=False)
        .exclude(day_status=EmployeeProfile.EmploymentStatus.TERMINATED)
        .prefetch_related(None).select_related(None).select_related("user")
        .only("employee_id", "user__first_name", "user__last_name").order_by("employee_id")
    )
    return {
        "effective_from": day,
        "departments": Department.objects.order_by("name", "pk"),
        "positions": Position.objects.filter(is_active=True).order_by("title", "pk"),
        "supervisors": supervisors,
        "employment_types": dict(EmployeeProfile.EmploymentType.choices),
    }


class OptionsDateSerializer(serializers.Serializer):
    effective_from = serializers.DateField(required=False)
