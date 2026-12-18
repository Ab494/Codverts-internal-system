import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.models import AuditLog
from apps.projects.vault import SecretsUnavailable
from .bulk_rotation_secrets import encrypt_bulk_password, decrypt_bulk_password

from .account_discovery import DiscoveryError
from .account_management_models import AdminResetDispatch, BulkRotationTarget, ManagedDeploymentAccount
from .models import Deployment
from .rotation_concurrency import (
    lock_rotation_deployments,
    ensure_no_alternative_rotation,
)


@sensitive_variables()
def queue_targets(operation):
    deployment_ids = [
        target["deployment"]
        for target in operation.targets
    ]

    lock_rotation_deployments(deployment_ids)
    ensure_no_alternative_rotation(deployment_ids)

    now = timezone.now()
    account_ids = [target["account"] for target in operation.targets]
    accounts = {
        account.pk: account
        for account in ManagedDeploymentAccount.objects.select_for_update()
        .filter(pk__in=account_ids).order_by("pk")
    }
    if AdminResetDispatch.objects.filter(
        request__account_id__in=account_ids,
        remote_status__in=["direct_pending", "scheduled", "queued", "processing", "receipt_pending"],
    ).exists():
        raise ValidationError({"detail": "A selected account already has a password change in progress."})
    jobs = []

    for target in operation.targets:
        job = BulkRotationTarget(
            operation=operation,
            account=accounts[target["account"]],
            origin=target["origin"],
            installation=target["installation"],
            next_attempt_at=now,
            remote_id=accounts[target["account"]].remote_id,
        )
        job.encrypted_password = encrypt_bulk_password(
            job, "Aa1!" + secrets.token_urlsafe(32),
        )
        jobs.append(job)

    BulkRotationTarget.objects.bulk_create(jobs)


@transaction.atomic
def claim_target():
    now = timezone.now()
    target = BulkRotationTarget.objects.select_for_update(skip_locked=True).filter(
        state__in=["queued", "checking"], next_attempt_at__lte=now,
    ).order_by("next_attempt_at", "pk").first()
    if target is None:
        return None
    submit = target.state == "queued"
    target.state = "checking"
    target.next_attempt_at = now + timedelta(minutes=2)
    target.save(update_fields=["state", "next_attempt_at"])
    return target, submit, target.next_attempt_at


@transaction.atomic
def finish_target(target, lease, state, *, expected_state="checking"):
    current = BulkRotationTarget.objects.select_for_update().get(pk=target.pk)
    if current.state != expected_state or current.next_attempt_at != lease:
        return
    current.state = state
    current.next_attempt_at = timezone.now() + timedelta(seconds=30) if state == "checking" else None
    if state in {"unavailable", "failed"}:
        current.encrypted_password = ""
    current.save(update_fields=["state", "next_attempt_at", "encrypted_password"])
    if state != "checking":
        AuditLog.objects.create(
            actor=target.operation.requester, action=AuditLog.Action.UPDATE,
            model_label="systems.BulkRotationTarget", object_id=str(target.pk),
            object_repr="Bulk rotation deployment result",
            changes={"operation_id": str(target.operation_id), "deployment_id": target.account.deployment_id, "outcome": state},
        )


@sensitive_variables()
def process_next_target():
    from .account_management import require_grant, verify_target

    claim = claim_target()
    if claim is None:
        return False
    target, submit, lease = claim
    deployment = target.account.deployment
    expired = timezone.now() >= target.operation.created_at + timedelta(hours=1)
    outcome = "checking"
    try:
        if submit:
            with transaction.atomic():
                from django.contrib.auth import get_user_model
                from .account_permissions import require_account_permission

                requester = get_user_model().objects.filter(
                    pk=target.operation.requester_id,
                    is_active=True,
                ).first()

                require_account_permission(requester, "bulk_rotate")
                require_grant(requester, deployment.pk, "request")
                verify_target(target.account, check_connection=True)
                if expired or not target.account.is_rotation_account:
                    raise ValidationError("The rotation target is no longer eligible.")
        client = receipt_client(target)
        receipt = (
            client.set_password(target.pk, target.remote_id, decrypt_bulk_password(target))
            if submit else client.get_receipt(target.pk)
        )
        if confirmed := receipt_outcome(receipt):
            outcome = confirmed
        elif expired:
            outcome = "needs_review"
    except (PermissionDenied, ValidationError, SecretsUnavailable):
        outcome = "unavailable" if submit else "needs_review"
    except DiscoveryError:
        if expired:
            outcome = "needs_review"
    finish_target(target, lease, outcome)
    return True


def receipt_client(target):
    from .account_reset_dispatch import direct_reset_client

    deployment = target.account.deployment

    if not target.remote_id or target.remote_id != target.account.remote_id:
        raise ValidationError("The administrator identity is unavailable or has changed.")

    if deployment.status != Deployment.Status.ACTIVE or deployment.environment_url != target.origin:
        raise ValidationError("The deployment changed.")
    client = direct_reset_client(deployment)
    if client is None or client.installation != target.installation:
        raise ValidationError("The connector identity changed.")
    return client


def receipt_outcome(receipt):
    if receipt == "password_changed":
        return BulkRotationTarget.State.CHANGED
    if receipt in {"password_rejected", "target_ineligible"}:
        return BulkRotationTarget.State.FAILED
    return None


def reconcile_uncertain_target(target):
    try:
        outcome = receipt_outcome(receipt_client(target).get_receipt(target.pk))
    except (DiscoveryError, ValidationError):
        outcome = None
    if outcome is not None:
        finish_target(target, None, outcome, expected_state="needs_review")
    target.refresh_from_db(fields=["state"])
    return target.state
