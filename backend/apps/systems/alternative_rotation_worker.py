from datetime import timedelta
from uuid import uuid4

from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.models import AuditLog
from apps.projects.vault import SecretsUnavailable

from .account_discovery import DiscoveryError
from .account_management_models import AlternativeRotationTarget
from .account_reset_dispatch import alternative_reset_client
from .alternative_rotation import active_operator, connector_binding
from .alternative_rotation_secrets import (
    AlternativeRotationBindingError,
    decrypt_rotation_password,
)
from .rotation_concurrency import (
    ensure_no_legacy_rotation,
    lock_rotation_deployments,
)


State = AlternativeRotationTarget.State

LEASE = timedelta(minutes=2)
RETRY = timedelta(seconds=30)
AUTHORIZATION_WINDOW = timedelta(hours=1)
RECONCILIATION_WINDOW = timedelta(hours=2)

FINAL_STATES = {
    State.CHANGED,
    State.FAILED,
    State.UNAVAILABLE,
}


@transaction.atomic
def claim_target():
    now = timezone.now()

    target = (
        AlternativeRotationTarget.objects
        .select_for_update(skip_locked=True)
        .filter(
            state__in=[State.QUEUED, State.CHECKING],
            next_attempt_at__lte=now,
        )
        .order_by("next_attempt_at", "pk")
        .first()
    )

    if target is None:
        return None

    target.state = State.CHECKING
    target.lease_token = uuid4()
    target.next_attempt_at = now + LEASE

    target.save(update_fields=[
        "state",
        "lease_token",
        "next_attempt_at",
    ])

    return target


@sensitive_variables()
def receipt_client(target):
    deployment = target.deployment

    if deployment.environment_url != target.environment_url:
        raise ValidationError("The deployment address changed.")

    installation, token = connector_binding(deployment)

    if installation != target.installation_id:
        raise ValidationError("The connector installation changed.")

    client = alternative_reset_client(deployment)

    if client.installation != target.installation_id:
        raise ValidationError("The connector identity changed.")

    return client, token


@sensitive_variables()
@transaction.atomic
def authorize_submission(target, expected_token):
    from .account_management import require_grant

    deployment = lock_rotation_deployments(
        [target.deployment_id],
    )[target.deployment_id]

    current = AlternativeRotationTarget.objects.select_for_update().get(
        pk=target.pk,
    )

    now = timezone.now()

    if (
        current.state != State.CHECKING
        or current.lease_token != target.lease_token
        or current.next_attempt_at is None
        or current.next_attempt_at <= now
        or current.submitted_at is not None
    ):
        raise ValidationError("The execution claim is unavailable.")

    if now >= current.authorized_at + AUTHORIZATION_WINDOW:
        raise ValidationError("Rotation authorization expired.")

    requester = active_operator(current.requester_id)

    from .account_permissions import require_account_permission

    require_account_permission(
        requester,
        "bulk_rotate" if current.bulk_operation_id else "rotate_password",
    )
    require_grant(requester, deployment.pk, "request")
    ensure_no_legacy_rotation([deployment.pk])

    installation, token = connector_binding(deployment)

    if (
        deployment.environment_url != current.environment_url
        or installation != current.installation_id
        or token != expected_token
    ):
        raise ValidationError("The connector binding changed.")

    password = decrypt_rotation_password(current)

    # Persist submission intent before performing any remote mutation.
    # A crashed worker must never cause a second password submission.
    current.submitted_at = now
    current.save(update_fields=["submitted_at"])

    return password


def receipt_outcome(receipt):
    if receipt == "password_changed":
        return State.CHANGED

    if receipt in {"password_rejected", "target_ineligible"}:
        return State.FAILED

    return None


@transaction.atomic
def finish_target(target, outcome):
    current = AlternativeRotationTarget.objects.select_for_update().get(
        pk=target.pk,
    )

    if (
        current.state != State.CHECKING
        or current.lease_token != target.lease_token
    ):
        return

    now = timezone.now()

    current.state = outcome
    current.checked_at = now
    current.lease_token = None

    current.next_attempt_at = (
        now + RETRY
        if outcome == State.CHECKING
        else None
    )

    if outcome in FINAL_STATES:
        current.completed_at = now

    current.save(update_fields=[
        "state",
        "checked_at",
        "lease_token",
        "next_attempt_at",
        "completed_at",
    ])

    if outcome != State.CHECKING:
        AuditLog.objects.create(
            actor_id=current.requester_id,
            action=AuditLog.Action.UPDATE,
            model_label="systems.AlternativeRotationTarget",
            object_id=str(current.pk),
            object_repr="Alternative administrator rotation",
            changes={
                "deployment_id": current.deployment_id,
                "outcome": outcome,
            },
        )


@sensitive_variables()
def process_next_target():
    target = claim_target()

    if target is None:
        return False

    outcome = State.CHECKING
    attempted = target.submitted_at is not None

    try:
        client, token = receipt_client(target)

        receipt = client.get_alternative_receipt(
            target.pk,
            target.remote_id,
            target.administrator_email,
        )

        if attempted:
            outcome = receipt_outcome(receipt) or State.CHECKING

        elif receipt is not None:
            # An unexpected pre-existing receipt must not authorize
            # execution or certify the locally stored password.
            outcome = State.UNCERTAIN

        else:
            password = authorize_submission(target, token)
            attempted = True

            receipt = client.set_alternative_password(
                target.pk,
                target.remote_id,
                target.administrator_email,
                password,
            )

            outcome = receipt_outcome(receipt) or State.CHECKING

    except (
        PermissionDenied,
        ValidationError,
        SecretsUnavailable,
        AlternativeRotationBindingError,
    ):
        outcome = State.UNCERTAIN if attempted else State.UNAVAILABLE

    except DiscoveryError:
        outcome = State.CHECKING

    now = timezone.now()

    if outcome == State.CHECKING:
        if attempted:
            if now >= target.authorized_at + RECONCILIATION_WINDOW:
                outcome = State.UNCERTAIN
        elif now >= target.authorized_at + AUTHORIZATION_WINDOW:
            outcome = State.UNAVAILABLE

    finish_target(target, outcome)

    return True


@sensitive_variables()
def reconcile_uncertain_target(target):
    if target.state != State.UNCERTAIN:
        return target.state

    if target.submitted_at is None:
        return target.state

    try:
        client, token = receipt_client(target)

        receipt = client.get_alternative_receipt(
            target.pk,
            target.remote_id,
            target.administrator_email,
        )

        outcome = receipt_outcome(receipt)

    except (
        DiscoveryError,
        ValidationError,
        SecretsUnavailable,
    ):
        outcome = None

    with transaction.atomic():
        current = (
            AlternativeRotationTarget.objects
            .select_for_update()
            .get(pk=target.pk)
        )

        if current.state != State.UNCERTAIN:
            return current.state

        current.checked_at = timezone.now()

        if outcome is not None:
            current.state = outcome
            current.completed_at = current.checked_at

            AuditLog.objects.create(
                actor_id=current.requester_id,
                action=AuditLog.Action.UPDATE,
                model_label="systems.AlternativeRotationTarget",
                object_id=str(current.pk),
                object_repr="Alternative rotation reconciliation",
                changes={
                    "deployment_id": current.deployment_id,
                    "outcome": outcome,
                },
            )

        current.save(update_fields=[
            "state",
            "checked_at",
            "completed_at",
        ])

        return current.state
