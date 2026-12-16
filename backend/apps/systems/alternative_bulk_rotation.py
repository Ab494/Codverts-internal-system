from datetime import timedelta
from secrets import token_urlsafe

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.models import AuditLog

from .account_discovery import DiscoveryError
from .account_email_lookup import lookup_deployment_account
from .account_management_models import (
    AlternativeRotationTarget,
    BulkRotationRequest,
)
from .account_reset_dispatch import ResetConnectorClient
from .alternative_rotation import (
    ACTIVE_STATES,
    active_operator,
    connector_binding,
)
from .alternative_rotation_secrets import encrypt_rotation_password
from .rotation_concurrency import (
    ensure_no_legacy_rotation,
    lock_rotation_deployments,
)


MAX_TARGETS = 100


def verify_identity(deployment, email):
    result = lookup_deployment_account(
        deployment, email, alternative=True,
    )

    if not isinstance(result, dict) or result.get("status") != "found":
        raise ValidationError({
            "deployment": deployment.pk,
            "detail": "Administrator eligibility could not be verified.",
        })

    try:
        remote_id = result["account"]["id"]
        verified_email = ResetConnectorClient.validate_alternative_identity(
            remote_id, result["account"]["email"],
        )
    except (DiscoveryError, KeyError, TypeError, ValueError):
        raise ValidationError("Invalid administrator identity.") from None

    if verified_email != email:
        raise ValidationError("Administrator identity mismatch.")

    return remote_id


@sensitive_variables()
def create_alternative_bulk_rotation(
    *,
    requester,
    deployments,
    email,
    reason,
    idempotency_key,
    current_password,
):
    from .account_management import (
        confirm_password,
        operator_deployments,
        require_grant,
        RequestConflict,
    )

    if transaction.get_connection().in_atomic_block:
        raise RuntimeError("Bulk authorization must start outside a transaction.")

    ids = sorted(set(deployments))

    if not ids or len(ids) > MAX_TARGETS or len(ids) != len(deployments):
        raise ValidationError("Select between 1 and 100 distinct deployments.")

    try:
        email = ResetConnectorClient.validate_alternative_identity(
            "validation", email,
        )
    except DiscoveryError:
        raise ValidationError("Invalid administrator email.") from None

    requester = active_operator(requester.pk)
    confirm_password(requester, current_password)
    authorized_at = timezone.now()

    selected = list(
        operator_deployments(requester)
        .filter(pk__in=ids, can_request=True)
        .order_by("pk")
    )

    if len(selected) != len(ids):
        raise PermissionDenied(
            "Rotation permission is required for every selected deployment.",
        )

    def validate_existing(operation):
        if (
            operation.reason != reason
            or not operation.targets
            or [item["deployment"] for item in operation.targets] != ids
            or any(
                item.get("mode") != "alternative"
                or item.get("email") != email
                for item in operation.targets
            )
        ):
            raise RequestConflict()

        return operation, False

    existing = BulkRotationRequest.objects.filter(
        requester=requester,
        idempotency_key=idempotency_key,
    ).first()

    if existing is not None:
        return validate_existing(existing)

    verified = {}

    for deployment in selected:
        installation, token = connector_binding(deployment)
        remote_id = verify_identity(deployment, email)

        verified[deployment.pk] = {
            "installation": installation,
            "token": token,
            "origin": deployment.environment_url,
            "remote_id": remote_id,
        }

    try:
        with transaction.atomic():
            locked = lock_rotation_deployments(ids)
            requester = active_operator(requester.pk)

            for deployment_id in ids:
                require_grant(requester, deployment_id, "request")

            existing = BulkRotationRequest.objects.filter(
                requester=requester,
                idempotency_key=idempotency_key,
            ).first()

            if existing is not None:
                return validate_existing(existing)

            if timezone.now() >= authorized_at + timedelta(hours=1):
                raise ValidationError("Rotation authorization expired.")

            ensure_no_legacy_rotation(ids)

            if AlternativeRotationTarget.objects.filter(
                deployment_id__in=ids,
                state__in=ACTIVE_STATES,
            ).exists():
                raise ValidationError(
                    "A selected deployment has an unresolved rotation.",
                )

            targets = []

            for deployment_id in ids:
                deployment = locked[deployment_id]
                identity = verified[deployment_id]
                installation, token = connector_binding(deployment)

                if (
                    installation != identity["installation"]
                    or token != identity["token"]
                    or deployment.environment_url != identity["origin"]
                ):
                    raise ValidationError({
                        "deployment": deployment_id,
                        "detail": "The connector binding changed.",
                    })

                targets.append({
                    "deployment": deployment_id,
                    "mode": "alternative",
                    "email": email,
                    "environment": deployment.environment,
                    "origin": deployment.environment_url,
                    "installation": installation,
                })

            operation = BulkRotationRequest.objects.create(
                requester=requester,
                idempotency_key=idempotency_key,
                reason=reason,
                targets=targets,
                requires_approval=False,
            )

            for deployment_id in ids:
                deployment = locked[deployment_id]
                identity = verified[deployment_id]

                target = AlternativeRotationTarget(
                    deployment=deployment,
                    requester=requester,
                    bulk_operation=operation,
                    idempotency_key=idempotency_key,
                    installation_id=identity["installation"],
                    environment_url=identity["origin"],
                    remote_id=identity["remote_id"],
                    administrator_email=email,
                    reason=reason,
                    authorized_at=authorized_at,
                    next_attempt_at=timezone.now(),
                )

                password = token_urlsafe(32) + "Aa1!"

                target.encrypted_password = encrypt_rotation_password(
                    target, password,
                )

                target.save(force_insert=True)

            AuditLog.objects.create(
                actor=requester,
                action=AuditLog.Action.CREATE,
                model_label="systems.BulkRotationRequest",
                object_id=str(operation.pk),
                object_repr="Bulk alternative administrator rotation",
                changes={
                    "deployment_ids": ids,
                    "mode": "alternative",
                    "target_count": len(ids),
                },
            )

            return operation, True

    except IntegrityError:
        raise ValidationError(
            "A conflicting bulk rotation already exists.",
        ) from None
