from uuid import uuid4

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from .account_connector_credentials import encrypt_enrollment, saved_connector_credentials
from .account_discovery import DiscoveryClient, DiscoveryError, sync_accounts
from .account_management_models import DeploymentConnectorCredentials
from .account_reset_dispatch import ResetConnectorClient


@sensitive_variables("secret", "reset_secret")
def enroll_deployment(
    deployment, *, installation, key_id, secret, mount,
    reset_key_id=None, reset_secret=None, check_only=False, actor=None, validate_only=False, expected_token=None,
):
    client = DiscoveryClient(deployment.environment_url, mount, installation, key_id, secret)
    writer = None
    if reset_key_id:
        writer = ResetConnectorClient(deployment.environment_url, mount, installation, reset_key_id, reset_secret or "")
        if client.key_id == writer.key_id or client.secret == writer.secret:
            raise DiscoveryError("Use distinct discovery and reset credentials.")
    if validate_only:
        return
    if writer is not None:
        if "set_admin_password" not in client.capabilities():
            raise DiscoveryError("The connector does not advertise direct password resets.")
        if writer.get_receipt(uuid4()) is not None:
            raise DiscoveryError("The connector returned a receipt for an unused verification operation ID.")
    return sync_accounts(deployment, client, check_only=check_only, actor=actor, expected_token=expected_token)


@sensitive_variables()
def save_deployment_enrollment(deployment, *, actor, **values):
    if values["check_only"]:
        return enroll_deployment(deployment, actor=actor, **values)

    encrypted_credentials = encrypt_enrollment(deployment, values)
    with transaction.atomic():
        count = enroll_deployment(deployment, actor=actor, **values)
        DeploymentConnectorCredentials.objects.update_or_create(
            deployment=deployment, defaults={
                "encrypted_credentials": encrypted_credentials, "last_checked_at": timezone.now(), "check_failed": False,
            },
        )
    return count


@sensitive_variables()
def verify_saved_connection(deployment, *, actor=None):
    started = timezone.now()
    entries = DeploymentConnectorCredentials.objects.filter(deployment=deployment)
    token = entries.values_list("encrypted_credentials", flat=True).first()
    if not token:
        raise DiscoveryError("Save a connection before refreshing it.")
    current = entries.filter(encrypted_credentials=token).filter(
        Q(last_checked_at__isnull=True) | Q(last_checked_at__lte=started),
    )
    try:
        saved = saved_connector_credentials(deployment)
        if saved is None:
            raise DiscoveryError("The saved connection was removed.")
        count = enroll_deployment(
            deployment, actor=actor,
            installation=saved["installation"], mount=saved["mount"],
            key_id=saved["key_id"], secret=saved["secret"],
            reset_key_id=saved["reset_key_id"], reset_secret=saved["reset_secret"], expected_token=token,
        )
    except DiscoveryError:
        current.update(last_checked_at=started, check_failed=True)
        raise
    current.update(last_checked_at=started, check_failed=False)
    return count, bool(saved["reset_key_id"])
