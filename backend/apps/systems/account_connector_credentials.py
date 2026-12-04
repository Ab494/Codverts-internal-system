import json

from django.views.decorators.debug import sensitive_variables

from apps.projects.vault import SecretsUnavailable, decrypt, encrypt

from .account_discovery import DiscoveryError
from .account_management_models import DeploymentAccountDiscoveryState, DeploymentConnectorCredentials


@sensitive_variables()
def encrypt_enrollment(deployment, values):
    return encrypt(json.dumps({
        "deployment_id": deployment.pk,
        "environment_url": deployment.environment_url,
        "installation": values["installation"],
        "mount": values["mount"],
        "key_id": values["key_id"],
        "secret": values["secret"],
        "reset_key_id": values.get("reset_key_id"),
        "reset_secret": values.get("reset_secret"),
    }))


@sensitive_variables()
def saved_connector_credentials(deployment):
    token = DeploymentConnectorCredentials.objects.filter(deployment=deployment).values_list(
        "encrypted_credentials", flat=True,
    ).first()
    if token is None:
        return None
    if not token:
        raise DiscoveryError("This deployment connection was revoked.")
    try:
        values = json.loads(decrypt(token))
    except (SecretsUnavailable, ValueError):
        raise DiscoveryError("The saved connector credentials cannot be read.") from None
    if (
        not isinstance(values, dict)
        or values.get("deployment_id") != deployment.pk
        or values.get("environment_url") != deployment.environment_url
        or not DeploymentAccountDiscoveryState.objects.filter(
            deployment=deployment, environment_url=deployment.environment_url,
            installation_id=values.get("installation"),
        ).exists()
    ):
        raise DiscoveryError("The saved connector credentials do not match the verified deployment.")
    return values
