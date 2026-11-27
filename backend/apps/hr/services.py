from django.db import transaction
from django.utils import timezone

from apps.organization.models import EmployeeProfile

from .models import EmploymentRecord


def employment_as_of(employee, on=None):
    """Return the latest record effective on the given date, if one exists."""
    return (
        employee.employment_records.filter(effective_from__lte=on or timezone.localdate())
        .select_related("position")
        .order_by("-effective_from", "-pk")
        .first()
    )


def _sync_profile(profile, today):
    record = employment_as_of(profile, today)
    if record is None:
        return False

    values = {
        "department_id": record.department_id,
        "supervisor_id": record.supervisor_id,
        "employment_type": record.employment_type,
        "employment_status": record.status,
    }
    if record.position_id is not None:
        max_length = EmployeeProfile._meta.get_field("job_title").max_length
        values["job_title"] = record.position.title[:max_length]

    changed_fields = []
    for field, value in values.items():
        if getattr(profile, field) != value:
            setattr(profile, field, value)
            changed_fields.append(field)
    if changed_fields:
        profile.save(update_fields=[*changed_fields, "updated_at"])
    return bool(changed_fields)


def apply_due_records(employee=None, today=None):
    """Refresh cached employment fields and return the number of changed profiles."""
    today = today or timezone.localdate()
    profiles = EmployeeProfile.objects.filter(
        pk__in=EmploymentRecord.objects.filter(effective_from__lte=today)
        .order_by()
        .values("employee_id")
    )
    if employee is not None:
        profiles = profiles.filter(pk=employee.pk)

    changed = 0
    for pk in profiles.order_by("pk").values_list("pk", flat=True).iterator():
        with transaction.atomic():
            profile = EmployeeProfile.objects.select_for_update().filter(pk=pk).first()
            if profile is not None:
                changed += _sync_profile(profile, today)
    return changed


@transaction.atomic
def add_employment_record(
    employee,
    *,
    effective_from,
    reason,
    department=None,
    position=None,
    supervisor=None,
    employment_type=EmployeeProfile.EmploymentType.FULL_TIME,
    status=EmployeeProfile.EmploymentStatus.ACTIVE,
    note="",
    recorded_by=None,
):
    """Append a validated record and refresh the employee's current profile."""
    profile = EmployeeProfile.objects.select_for_update().get(pk=employee.pk)
    record = EmploymentRecord(
        employee=profile,
        effective_from=effective_from,
        reason=reason,
        department=department,
        position=position,
        supervisor=supervisor,
        employment_type=employment_type,
        status=status,
        note=note,
        recorded_by=recorded_by,
    )
    record.full_clean()
    record.save()
    _sync_profile(profile, timezone.localdate())
    return record
