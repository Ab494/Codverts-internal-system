from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import ValidationError

from .bulk_rotation_secrets import decrypt_bulk_password

from .account_management_models import (
    AdminResetDispatch,
    AlternativeRotationTarget,
    BulkRotationTarget,
)
from .alternative_rotation_secrets import decrypt_rotation_password
from .shared_rotation_secrets import decrypt_dispatch_password


ACTIVE_OR_CHANGED = (
    "queued",
    "checking",
    "needs_review",
    "password_changed",
)

INDIVIDUAL_BLOCKING_STATES = (
    "",
    "scheduled",
    "direct_pending",
    "queued",
    "processing",
    "receipt_pending",
    "needs_review",
    "link_sent",
    "password_changed",
)


def latest_shared_operation(account):
    individual = AdminResetDispatch.objects.filter(
        request__account=account,
        remote_status__in=INDIVIDUAL_BLOCKING_STATES,
    ).select_related(
        "request__account__deployment",
    ).order_by("-request__created_at", "-pk").first()

    bulk = BulkRotationTarget.objects.filter(
        account=account,
        state__in=ACTIVE_OR_CHANGED,
    ).select_related(
        "operation", "account__deployment",
    ).order_by("-operation__created_at", "-pk").first()

    candidates = []

    if individual:
        candidates.append((
            individual.request.created_at,
            "shared-individual",
            individual,
        ))

    if bulk:
        candidates.append((
            bulk.operation.created_at,
            "shared-bulk",
            bulk,
        ))

    if not candidates:
        return None

    if len(candidates) == 2 and candidates[0][0] == candidates[1][0]:
        return None

    return max(candidates, key=lambda item: item[0])


def latest_alternative_operation(deployment_id, email):
    return AlternativeRotationTarget.objects.filter(
        deployment_id=deployment_id,
        administrator_email__iexact=email,
        state__in=ACTIVE_OR_CHANGED,
    ).order_by("-created_at", "-pk").first()


@sensitive_variables()
def reveal_operation_password(source, operation):
    if source == "shared-individual":
        return decrypt_dispatch_password(operation)

    if operation.state != "password_changed":
        raise ValidationError(
            "The latest password change has not been confirmed."
        )

    if not operation.encrypted_password:
        raise ValidationError("No stored password is available.")

    if source == "shared-bulk":
        return decrypt_bulk_password(operation)

    if source == "alternative":
        return decrypt_rotation_password(operation)

    raise ValidationError("Invalid password source.")


def validate_vault_binding(deployment, origin, installation):
    from .account_management_models import (
        DeploymentAccountDiscoveryState,
        DeploymentConnectorCredentials,
    )
    from .models import Deployment

    if deployment.status != Deployment.Status.ACTIVE:
        raise ValidationError("The deployment is unavailable.")

    if deployment.environment_url != origin:
        raise ValidationError("The deployment address has changed.")

    if not DeploymentAccountDiscoveryState.objects.filter(
        deployment=deployment,
        environment_url=origin,
        installation_id=installation,
    ).exists():
        raise ValidationError("The connector identity has changed.")

    if not DeploymentConnectorCredentials.objects.filter(
        deployment=deployment,
        check_failed=False,
    ).exclude(encrypted_credentials="").exists():
        raise ValidationError("The connector is unavailable.")


def validate_shared_vault_account(account):
    if (
        not account.enabled
        or account.protected
        or not account.eligible_admin
        or not account.is_rotation_account
    ):
        raise ValidationError("The administrator account is unavailable.")


def shared_vault_record(account):
    validate_shared_vault_account(account)

    latest = latest_shared_operation(account)
    if latest is None:
        raise ValidationError("No confirmed password is available.")

    changed_at, source, operation = latest

    if source == "shared-individual":
        origin = operation.environment_url
        installation = operation.installation_id
        state = operation.remote_status

        if operation.remote_id != account.remote_id:
            raise ValidationError("The administrator identity has changed.")
    else:
        origin = operation.origin
        installation = operation.installation
        state = operation.state

        if not operation.remote_id or operation.remote_id != account.remote_id:
            raise ValidationError("The administrator identity has changed or is unverified.")


        snapshot = next((
            item for item in operation.operation.targets
            if item.get("account") == account.pk
        ), None)

        if (
            snapshot is None
            or snapshot.get("deployment") != account.deployment_id
            or snapshot.get("origin") != origin
            or snapshot.get("installation") != installation
        ):
            raise ValidationError("The rotation identity has changed.")

    validate_vault_binding(account.deployment, origin, installation)

    if state != "password_changed" or not operation.encrypted_password:
        raise ValidationError("No confirmed password is available.")

    if AlternativeRotationTarget.objects.filter(
        deployment_id=account.deployment_id,
        remote_id=account.remote_id,
        created_at__gte=changed_at,
        state__in=ACTIVE_OR_CHANGED,
    ).exists():
        raise ValidationError("A newer administrator operation exists.")

    return source, operation, changed_at


def alternative_vault_record(operation):
    deployment = operation.deployment

    latest = latest_alternative_operation(
        deployment.pk,
        operation.administrator_email,
    )

    if latest is None or latest.pk != operation.pk:
        raise ValidationError("The password record has changed.")

    if operation.state != "password_changed":
        raise ValidationError("The latest password change is not confirmed.")

    if not operation.encrypted_password:
        raise ValidationError("No stored password is available.")

    validate_vault_binding(
        deployment,
        operation.environment_url,
        operation.installation_id,
    )

    if AlternativeRotationTarget.objects.filter(
        deployment=deployment,
        remote_id=operation.remote_id,
        created_at__gte=operation.created_at,
        state__in=ACTIVE_OR_CHANGED,
    ).exclude(pk=operation.pk).exists():
        raise ValidationError("A newer administrator operation exists.")

    if AdminResetDispatch.objects.filter(
        request__account__deployment=deployment,
        remote_id=operation.remote_id,
        request__created_at__gte=operation.created_at,
        remote_status__in=INDIVIDUAL_BLOCKING_STATES,
    ).exists():
        raise ValidationError("A newer shared administrator operation exists.")

    from django.db.models import Q

    if BulkRotationTarget.objects.filter(
        Q(remote_id=operation.remote_id) | Q(remote_id=""),
        account__deployment=deployment,
        operation__created_at__gte=operation.created_at,
        state__in=ACTIVE_OR_CHANGED,
    ).exists():
        raise ValidationError("A newer bulk administrator operation exists.")

    return operation


@sensitive_variables()
def vault_connector_snapshot(deployment_id, *, lock=False):
    from .account_management_models import (
        DeploymentAccountDiscoveryState,
        DeploymentConnectorCredentials,
    )
    from .models import Deployment

    deployments = Deployment.objects.filter(
        pk=deployment_id,
        status=Deployment.Status.ACTIVE,
    )

    discovery = DeploymentAccountDiscoveryState.objects.filter(
        deployment_id=deployment_id,
    )

    credentials = DeploymentConnectorCredentials.objects.filter(
        deployment_id=deployment_id,
        check_failed=False,
    ).exclude(encrypted_credentials="")

    if lock:
        deployments = deployments.select_related(None).order_by(
            "pk"
        ).select_for_update(of=("self",))

        discovery = discovery.select_related(None).order_by(
            "pk"
        ).select_for_update(of=("self",))

        credentials = credentials.select_related(None).order_by(
            "pk"
        ).select_for_update(of=("self",))

    deployment = deployments.first()
    state = discovery.first()
    credential = credentials.first()

    if (
        deployment is None
        or state is None
        or credential is None
        or not state.installation_id
        or state.environment_url != deployment.environment_url
    ):
        raise ValidationError("The connector is unavailable.")

    return (
        deployment.pk,
        deployment.environment_url,
        state.pk,
        state.installation_id,
        credential.pk,
        credential.encrypted_credentials,
    )


@sensitive_variables()
def require_vault_connector_snapshot(deployment_id, expected):
    if vault_connector_snapshot(deployment_id, lock=True) != expected:
        raise ValidationError(
            "The connector changed during verification. Refresh the vault."
        )


@sensitive_variables()
def verify_live_vault_identity(deployment, email, remote_id, *, alternative=False):
    from .account_email_lookup import lookup_deployment_account

    if not remote_id:
        raise ValidationError("The administrator identity is unverified.")

    email = email.strip().lower()

    snapshot = vault_connector_snapshot(deployment.pk)

    if snapshot[1] != deployment.environment_url:
        raise ValidationError("The deployment address has changed.")

    result = lookup_deployment_account(
        deployment,
        email,
        alternative=alternative,
    )

    if result != {
        "status": "found",
        "account": {
            "id": remote_id,
            "email": email,
        },
    }:
        raise ValidationError(
            "The administrator account could not be verified. "
            "Password retrieval is unavailable."
        )

    if vault_connector_snapshot(deployment.pk) != snapshot:
        raise ValidationError("The connector changed during verification.")

    return snapshot
