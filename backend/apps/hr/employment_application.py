"""Apply approved employment revisions on or after their effective date."""
from django.core.exceptions import ObjectDoesNotExist, ValidationError as ModelError
from django.db import DatabaseError, connection, transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.organization.models import Department, EmployeeProfile

from .employment_approvals import recheck, valid_actor
from .employment_drafts import DraftConflict
from .models import (
    EmploymentApplicationAttempt as Attempt, EmploymentChangeRequest, EmploymentDecision,
    EmploymentRecord, EmploymentReviewHold, EmploymentSubmission, Position,
)
from .services import add_employment_record


def due_ids():
    return EmploymentSubmission.objects.filter(
        decision__outcome=EmploymentDecision.Outcome.APPROVED,
        revision__effective_from__lte=timezone.localdate(),
        attempts__isnull=True,
    ).order_by("revision__effective_from", "pk").values_list("pk", flat=True)


def _append(employee, revision, actor):
    # Different employees can simultaneously propose reporting to one another.
    # Serialize the final graph read and append across application workers.
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(18321, 3024)")
    recheck(employee, revision, actor)
    if revision.comparison["effective_from"] != revision.effective_from.isoformat():
        raise DraftConflict()
    after = revision.comparison["after"]
    reason = (EmploymentRecord.Reason.CONTRACT_CHANGE
              if revision.kind == "employment_type" else revision.kind)
    return add_employment_record(
        employee, effective_from=revision.effective_from, reason=reason,
        department=Department.objects.get(pk=after["department"]) if after["department"] else None,
        position=Position.objects.get(pk=after["position"], is_active=True) if after["position"] else None,
        supervisor=User.objects.get(pk=after["supervisor"], is_active=True) if after["supervisor"] else None,
        employment_type=after["employment_type"], status=after["status"], recorded_by=actor,
    )


@transaction.atomic
def apply_submission(pk, *, source="command"):
    """Return an attempt, or None if no work is eligible. Never override the clock."""
    if source not in ("command", "approval", "retry"):
        raise ValueError("Invalid application source")
    target = EmploymentSubmission.objects.select_related("revision__request", "route").get(pk=pk)
    revision = target.revision
    employee = EmployeeProfile.objects.select_for_update().get(pk=revision.request.employee_id)
    draft = EmploymentChangeRequest.objects.select_for_update().get(pk=revision.request_id)
    decision = EmploymentDecision.objects.select_related("actor").filter(
        submission=target, outcome=EmploymentDecision.Outcome.APPROVED,
    ).first()
    if not decision or revision.effective_from > timezone.localdate():
        return None
    prior = target.attempts.first()
    if prior and prior.result == Attempt.Result.APPLIED:
        return None
    if (source == "retry") != bool(prior):
        return None
    hold = EmploymentReviewHold.objects.filter(employee=employee, submission=target)
    result = Attempt.Result.BLOCKED
    if draft.status != "draft" or draft.revisions.first().pk != revision.pk or not hold.exists():
        code = "review_changed"
    elif not valid_actor(decision.actor, override=decision.admin_override, permission_review=decision.permission_review,
                         role_id=target.route.role_id if target.route_id else None,
                         named=target.approver_id, requester=draft.requester_id, subject=employee.user_id):
        code = "reviewer_ineligible"
    else:
        try:
            with transaction.atomic():
                record = _append(employee, revision, decision.actor)
                attempt = Attempt.objects.create(
                    submission=target, source=source, result=Attempt.Result.APPLIED, record=record,
                )
                hold.delete()
                return attempt
        except PermissionDenied:
            code = "evidence_access"
        except (ValidationError, ModelError, DraftConflict, ObjectDoesNotExist):
            code = "comparison_invalid"
        except DatabaseError:
            result, code = Attempt.Result.FAILED, "database_error"
    return Attempt.objects.create(submission=target, source=source, result=result, code=code)
