from datetime import timedelta
from secrets import compare_digest
from uuid import UUID

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from rest_framework.exceptions import PermissionDenied, ValidationError

from .account_connector_credentials import saved_connector_credentials
from .account_discovery import DiscoveryError
from .account_email_lookup import lookup_deployment_account
from .account_management_models import (
    AlternativeRotationTarget,
    DeploymentConnectorCredentials,
)
from .alternative_rotation_secrets import (
    AlternativeRotationBindingError,
    decrypt_rotation_password,
    encrypt_rotation_password,
    validate_rotation_password,
)
from .models import Deployment
from .rotation_concurrency import (
    ensure_no_legacy_rotation,
    lock_rotation_deployments,
)


ACTIVE_STATES = (
    AlternativeRotationTarget.State.QUEUED,
    AlternativeRotationTarget.State.CHECKING,
    AlternativeRotationTarget.State.UNCERTAIN,
)


def active_operator(user_id):
    user = get_user_model().objects.filter(
        pk=user_id,
        is_active=True,
    ).first()

    if user is None:
        raise PermissionDenied("Operator access is unavailable.")

    return user


@sensitive_variables()
def connector_binding(deployment):
    if deployment.status != Deployment.Status.ACTIVE:
        raise ValidationError("The deployment is unavailable.")

    token = DeploymentConnectorCredentials.objects.filter(
        deployment=deployment,
        check_failed=False,
    ).values_list(
        "encrypted_credentials", flat=True,
    ).first()

    if not token:
        raise ValidationError(
            "Refresh the deployment connection before rotating passwords.",
        )

    try:
        saved = saved_connector_credentials(deployment)

        if (
            not saved
            or not saved.get("reset_key_id")
            or not saved.get("reset_secret")
            or saved["reset_key_id"] == saved["key_id"]
            or saved["reset_secret"] == saved["secret"]
        ):
            raise DiscoveryError("Write access unavailable.")

        installation = saved["installation"]

        if not isinstance(installation, str) or not installation:
            raise DiscoveryError("Invalid installation.")

    except (DiscoveryError, KeyError, TypeError, ValueError):
        raise ValidationError(
            "Verified connector write credentials are required.",
        ) from None

    return installation, token


@sensitive_variables()
def create_alternative_rotation(
    *,
    requester,
    deployment_id,
    email,
    password,
    reason,
    idempotency_key,
    current_password,
):
    from .account_management import (
        confirm_password,
        require_grant,
    )
    from .account_reset_dispatch import ResetConnectorClient

    if transaction.get_connection().in_atomic_block:
        raise RuntimeError(
            "Rotation authorization must start outside a transaction.",
        )

    try:
        idempotency_key = UUID(str(idempotency_key))
    except (ValueError, TypeError):
        raise ValidationError("Invalid operation key.") from None

    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
        raise ValidationError("A valid rotation reason is required.")

    reason = reason.strip()

    if not isinstance(email, str):
        raise ValidationError("Invalid administrator email.")

    try:
        email = ResetConnectorClient.validate_alternative_identity(
            "validation", email,
        )
    except DiscoveryError:
        raise ValidationError("Invalid administrator email.") from None

    if not isinstance(current_password, str) or not 1 <= len(current_password) <= 1024:
        raise ValidationError("Invalid password confirmation.")

    try:
        validate_rotation_password(password)
    except AlternativeRotationBindingError:
        raise ValidationError("Invalid rotation password.") from None

    requester = active_operator(requester.pk)

    confirm_password(requester, current_password)
    authorized_at = timezone.now()

    with transaction.atomic():
        require_grant(requester, deployment_id, "request")

    deployment = Deployment.objects.filter(
        pk=deployment_id,
        status=Deployment.Status.ACTIVE,
    ).first()

    if deployment is None:
        raise ValidationError("The deployment is unavailable.")

    verified_url = deployment.environment_url
    installation, token = connector_binding(deployment)

    result = lookup_deployment_account(
        deployment,
        email,
        alternative=True,
    )

    if not isinstance(result, dict) or result.get("status") != "found":
        raise ValidationError(
            "The administrator is not verified for password rotation.",
        )

    try:
        remote_id = result["account"]["id"]

        verified_email = (
            ResetConnectorClient.validate_alternative_identity(
                remote_id,
                result["account"]["email"],
            )
        )
    except (DiscoveryError, KeyError, TypeError, ValueError):
        raise ValidationError(
            "Invalid administrator identity.",
        ) from None

    if verified_email != email:
        raise ValidationError("Administrator identity mismatch.")

    try:
        with transaction.atomic():
            deployment = lock_rotation_deployments(
                [deployment_id],
            )[deployment_id]

            requester = active_operator(requester.pk)

            require_grant(
                requester, deployment.pk, "request",
            )

            current_installation, current_token = connector_binding(
                deployment,
            )

            if (
                deployment.environment_url != verified_url
                or current_installation != installation
                or current_token != token
            ):
                raise ValidationError(
                    "The deployment connection changed. Verify again.",
                )

            existing = AlternativeRotationTarget.objects.filter(
                requester=requester,
                deployment=deployment,
                idempotency_key=idempotency_key,
            ).first()

            if existing is not None:
                try:
                    same_password = compare_digest(
                        decrypt_rotation_password(existing).encode("utf-8"),
                        password.encode("utf-8"),
                    )
                except AlternativeRotationBindingError:
                    raise ValidationError(
                        "The stored operation identity is invalid.",
                    ) from None

                if (
                    existing.remote_id != remote_id
                    or existing.administrator_email != email
                    or existing.installation_id != installation
                    or existing.environment_url != deployment.environment_url
                    or existing.reason != reason
                    or existing.bulk_operation_id is not None
                    or not same_password
                ):
                    raise ValidationError(
                        "This operation key belongs to a different request.",
                    )

                return existing, False

            if AlternativeRotationTarget.objects.filter(
                deployment=deployment,
                state__in=ACTIVE_STATES,
            ).exists():
                raise ValidationError(
                    "Another administrator rotation is unresolved.",
                )

            ensure_no_legacy_rotation([deployment.pk])

            now = timezone.now()

            if now >= authorized_at + timedelta(hours=1):
                raise ValidationError(
                    "Rotation authorization expired. Confirm again.",
                )

            target = AlternativeRotationTarget(
                deployment=deployment,
                requester=requester,
                idempotency_key=idempotency_key,
                installation_id=installation,
                environment_url=deployment.environment_url,
                remote_id=remote_id,
                administrator_email=email,
                reason=reason,
                authorized_at=authorized_at,
                next_attempt_at=now,
            )

            target.encrypted_password = encrypt_rotation_password(
                target, password,
            )

            target.save(force_insert=True)

            return target, True

    except IntegrityError:
        raise ValidationError(
            "A conflicting rotation operation already exists.",
        ) from None
