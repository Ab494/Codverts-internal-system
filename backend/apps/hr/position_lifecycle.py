"""Controlled writes for the position register and the hiring wizard."""
from django.db import connection, transaction
from django.db.models import OuterRef, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException

from apps.audit.models import AuditLog
from apps.organization.models import Department, EmployeeProfile

from .models import EmploymentChangeRevision, EmploymentRecord, EmploymentReviewHold, Position


class PositionConflict(APIException):
    status_code = 409
    default_detail = "This position changed. Refresh the register and try again."


class RequestFields(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict) or set(data) - set(self.fields):
            raise serializers.ValidationError({"detail": "Unexpected position fields."})
        return super().to_internal_value(data)


class CreatePosition(RequestFields):
    title = serializers.CharField(max_length=120)
    department = serializers.PrimaryKeyRelatedField(queryset=Department.objects.all(), allow_null=True)
    description = serializers.CharField(required=False, allow_blank=True, max_length=4000)


class Transition(RequestFields):
    updated_at = serializers.DateTimeField()
    reason = serializers.CharField(max_length=500)


class EditPosition(Transition):
    title = serializers.CharField(required=False, max_length=120)
    department = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), required=False, allow_null=True,
    )
    description = serializers.CharField(required=False, allow_blank=True, max_length=4000)


def _serialize_names():
    # Hiring and register writes share this small critical section on PostgreSQL.
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(18321, 4026)")


def _title(value):
    title = " ".join(value.split())
    if not title or len(title) > 120:
        raise serializers.ValidationError({"title": "Enter a position title of up to 120 characters."})
    return title


def _match(title, department, exclude=None):
    rows = Position.objects.filter(department=department).exclude(pk=exclude)
    # Include old spellings with repeated spaces and inactive positions.
    key = title.casefold()
    return [pk for pk, name in rows.values_list("pk", "title").iterator()
            if " ".join(name.split()).casefold() == key]


def _audit(actor, job, operation, changes):
    AuditLog.objects.create(
        actor=actor, model_label="hr.Position", object_id=str(job.pk),
        object_repr=f"{job.position_code} {job.title}"[:255],
        action=AuditLog.Action.CREATE if operation == "create" else AuditLog.Action.UPDATE,
        changes={"operation": {"old": "", "new": operation}, **changes},
    )


@transaction.atomic
def create_position(actor, *, title, department, description="", hiring=False):
    _serialize_names()
    title = _title(title)
    existing = _match(title, department)
    if existing:
        if hiring and len(existing) == 1:
            return Position.objects.get(pk=existing[0])
        raise serializers.ValidationError({"title": "This title already exists in this scope. Check inactive positions too."})
    job = Position.objects.create(title=title, department=department, description=description)
    _audit(actor, job, "create", {
        "title": {"old": None, "new": title},
        "department": {"old": None, "new": job.department_id},
    })
    return job


def _identity_used(job):
    return (
        job.employment_records.exists() or job.capacity_revisions.exists()
        or EmploymentChangeRevision.objects.filter(comparison__after__position=job.pk).exists()
        or EmploymentChangeRevision.objects.filter(comparison__before__position=job.pk).exists()
    )


def _check_retirement(job):
    today = timezone.localdate()
    latest = EmploymentRecord.objects.filter(
        employee_id=OuterRef("employee_id"), effective_from__lte=today,
    ).order_by("-effective_from", "-pk").values("pk")[:1]
    active = job.employment_records.exclude(status=EmployeeProfile.EmploymentStatus.TERMINATED)
    if active.filter(pk=Subquery(latest)).exists():
        raise PositionConflict("Reassign current employees before deactivating this position.")
    # Count only the final correction for each future day.
    final = EmploymentRecord.objects.filter(
        employee_id=OuterRef("employee_id"), effective_from=OuterRef("effective_from"),
    ).order_by("-pk").values("pk")[:1]
    if active.filter(effective_from__gt=today, pk=Subquery(final)).exists():
        raise PositionConflict("Resolve scheduled assignments before deactivating this position.")
    if EmploymentReviewHold.objects.filter(submission__revision__comparison__after__position=job.pk).exists():
        raise PositionConflict("An open employment review references this position.")


@transaction.atomic
def change_position(actor, pk, operation, *, updated_at, reason, **fields):
    if operation == "edit":
        _serialize_names()
    job = get_object_or_404(Position.objects.select_for_update(), pk=pk)
    if job.updated_at != updated_at:
        raise PositionConflict()
    if operation == "edit":
        if not job.is_active:
            raise PositionConflict("Reactivate the position before editing it.")
        if "title" in fields:
            fields["title"] = _title(fields["title"])
        title = fields.get("title", job.title)
        department = fields.get("department", job.department)
        if title != job.title or department != job.department:
            if _identity_used(job):
                raise PositionConflict("History references this position. Create a new position for a different title or department.")
            if _match(title, department, job.pk):
                raise serializers.ValidationError({"title": "A position with this title already exists in this scope."})
    elif operation in ("deactivate", "reactivate"):
        enabled = operation == "reactivate"
        if job.is_active == enabled:
            raise PositionConflict("This position already has the requested status.")
        if not enabled:
            _check_retirement(job)
        fields = {"is_active": enabled}
    else:
        raise ValueError("Unknown position operation")
    changes = {}
    for field, value in fields.items():
        old = getattr(job, field)
        if value == old:
            continue
        setattr(job, field, value)
        if field == "department":
            old, value = getattr(old, "pk", None), job.department_id
        if field == "description":
            old, value = "hidden", "hidden"
        changes[field] = {"old": old, "new": value}
    if not changes:
        raise serializers.ValidationError({"detail": "Change at least one field."})
    job.save(update_fields=[*changes, "updated_at"])
    changes["reason"] = {"old": "", "new": reason}
    _audit(actor, job, operation, changes)
    return job


def lock_proposed_position(proposal):
    # Call inside the draft or submission transaction before previewing.
    if proposal.get("position"):
        Position.objects.select_for_update().filter(pk=proposal["position"]).first()
