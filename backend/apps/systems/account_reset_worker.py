from datetime import timedelta
from uuid import uuid4

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .account_discovery import DiscoveryError
from .account_management_models import AdminResetDispatch
from .account_reset_dispatch import ApprovalExpired, DispatchBlocked, TERMINAL, dispatch_reset, record_receipt

LEASE = timedelta(minutes=2)
RETRY = timedelta(seconds=30)
RECONCILIATION_WINDOW = timedelta(hours=2)
FINAL = TERMINAL | {"blocked", "needs_review"}


@transaction.atomic
def claim_reset(scope, *, direct_only=False):
    now = timezone.now()
    jobs = (
        AdminResetDispatch.objects.select_for_update(skip_locked=True, of=("self",))
        .filter(
            next_attempt_at__lte=now, request__account__deployment_id=scope.deployment_id,
            environment_url=scope.environment_url, installation_id=scope.installation_id,
        )
        .order_by("next_attempt_at", "pk")
    )
    if direct_only:
        jobs = jobs.filter(remote_status="direct_pending")
    job = jobs.first()
    if job:
        job.lease_token = uuid4()
        job.next_attempt_at = now + LEASE
        job.save(update_fields=["lease_token", "next_attempt_at"])
    return job


@transaction.atomic
def finish_attempt(job, outcome=None):
    current = AdminResetDispatch.objects.select_for_update().get(pk=job.pk)
    if current.lease_token != job.lease_token:
        return
    if current.remote_status not in FINAL and outcome:
        record_receipt(current, outcome)
        current.refresh_from_db(fields=["remote_status"])
    current.lease_token = None
    current.next_attempt_at = None if current.remote_status in FINAL else timezone.now() + RETRY
    current.save(update_fields=["lease_token", "next_attempt_at"])


def run_one_reset(scope, client, *, direct_only=False):
    job = claim_reset(scope, direct_only=direct_only)
    if job is None:
        return False

    def verify_lease():
        if not AdminResetDispatch.objects.filter(
            pk=job.pk, lease_token=job.lease_token, next_attempt_at__gt=timezone.now(),
        ).exclude(remote_status__in=FINAL).exists():
            raise DiscoveryError("The worker lost its claim before submission.")

    outcome = None
    if job.request.decided_at is None or timezone.now() >= job.request.decided_at + RECONCILIATION_WINDOW:
        outcome = "needs_review"
    elif job.remote_status not in FINAL:
        try:
            dispatch_reset(job.request_id, client, before_submit=verify_lease)
        except ApprovalExpired:
            outcome = "expired"
        except (DispatchBlocked, ValidationError):
            outcome = "blocked"
        except DiscoveryError:
            # A transport failure records receipt_pending where possible.
            # The next attempt reads the same operation ID before submitting.
            pass
    finish_attempt(job, outcome)
    return True
