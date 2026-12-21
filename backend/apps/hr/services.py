from django.db import IntegrityError, transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import Role, User
from apps.accounts.permissions import has_code
from apps.organization.models import EmployeeProfile

from .position_lifecycle import create_position
from .models import EmployeePrivate, EmploymentRecord, Position, SECRET_FIELDS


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
    if position is not None:
        position = Position.objects.select_for_update().get(pk=position.pk)
        if not position.is_active and effective_from >= timezone.localdate() and status != "terminated":
            raise ValidationError({"position": "Choose an active position."})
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


@sensitive_variables()
def hire_employee(
    *, actor, existing_user=None, new_account=None, employee_id, date_hired, employment_type,
    department=None, position=None, position_title="", supervisor=None, private_details=None,
):
    try:
        with transaction.atomic():
            if existing_user is not None:
                user = User.objects.select_for_update().filter(pk=existing_user.pk, is_active=True).first()
                if user is None or EmployeeProfile.objects.filter(user=user).exists():
                    raise ValidationError({"existing_user": "Choose an active account without a profile."})
            else:
                if User.objects.filter(email__iexact=new_account["email"]).exists():
                    raise ValidationError({"new_account": "An account already uses this email. Choose the existing account."})
                user = User.objects.create_user(**new_account)
                user.roles.add(Role.objects.get(slug="employee"))

            if position is None:
                if not has_code(actor, "people.manage_positions"):
                    raise PermissionDenied("Your role cannot add positions. Choose an existing position.")
                position = create_position(actor, title=position_title, department=department, hiring=True)
            position = Position.objects.select_for_update().filter(pk=position.pk, is_active=True).first()
            if position is None:
                raise ValidationError({"position": "Choose an active position."})
            if position.department_id is not None:
                if department is not None and department.pk != position.department_id:
                    raise ValidationError({"position": "Choose a position in the selected department."})
                department = position.department

            title_length = EmployeeProfile._meta.get_field("job_title").max_length
            profile = EmployeeProfile.objects.create(
                user=user, employee_id=employee_id, date_hired=date_hired,
                department=department, job_title=position.title[:title_length],
                supervisor=supervisor, employment_type=employment_type,
            )
            add_employment_record(
                profile, effective_from=date_hired, reason=EmploymentRecord.Reason.HIRED,
                department=department, position=position, supervisor=supervisor,
                employment_type=employment_type, recorded_by=actor,
            )

            if private_details:
                private = EmployeePrivate(employee=profile)
                for field, value in private_details.items():
                    if field in SECRET_FIELDS:
                        private.set_secret(field, value)
                    else:
                        setattr(private, field, value)
                private.save()
    except IntegrityError:
        raise ValidationError("An account, employee ID or identifier is already in use. Check the details and try again.") from None
    return profile
