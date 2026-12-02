from uuid import uuid4

from django.db import transaction
from django.views.decorators.debug import sensitive_variables

from .account_connector_credentials import encrypt_enrollment
from .account_discovery import DiscoveryClient, DiscoveryError, sync_accounts
from .account_management_models import DeploymentConnectorCredentials
from .account_reset_dispatch import ResetConnectorClient


@sensitive_variables("secret", "reset_secret")
def enroll_deployment(
    deployment, *, installation, key_id, secret, mount,
    reset_key_id=None, reset_secret=None, check_only=False, actor=None, validate_only=False,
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
    return sync_accounts(deployment, client, check_only=check_only, actor=actor)


@sensitive_variables()
def save_deployment_enrollment(deployment, *, actor, **values):
    if values["check_only"]:
        return enroll_deployment(deployment, actor=actor, **values)

    encrypted_credentials = encrypt_enrollment(deployment, values)
    with transaction.atomic():
        count = enroll_deployment(deployment, actor=actor, **values)
        DeploymentConnectorCredentials.objects.update_or_create(
            deployment=deployment, defaults={"encrypted_credentials": encrypted_credentials},
        )
    return count
