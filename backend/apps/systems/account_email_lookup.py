from django.views.decorators.debug import sensitive_variables

from .account_connector_credentials import saved_connector_credentials
from .account_discovery import DiscoveryClient, DiscoveryError
from .account_management_models import (
    DeploymentAccountDiscoveryState,
    DeploymentConnectorCredentials,
)
from .models import Deployment


@sensitive_variables()
def lookup_deployment_account(deployment, email):
    if deployment.status != Deployment.Status.ACTIVE:
        return {"status": "unavailable"}

    credentials = DeploymentConnectorCredentials.objects.filter(
        deployment=deployment,
    )

    token = credentials.values_list(
        "encrypted_credentials", flat=True,
    ).first()

    if not token:
        return {"status": "not_configured"}

    try:
        saved = saved_connector_credentials(deployment)

        if saved is None:
            return {"status": "not_configured"}

        connector = DiscoveryClient(
            deployment.environment_url,
            saved["mount"],
            saved["installation"],
            saved["key_id"],
            saved["secret"],
        )

        result = connector.lookup_account(email)

    except (DiscoveryError, KeyError, TypeError, ValueError):
        return {"status": "unavailable"}

    if not Deployment.objects.filter(
        pk=deployment.pk,
        environment_url=deployment.environment_url,
        status=Deployment.Status.ACTIVE,
    ).exists():
        return {"status": "unavailable"}

    if not credentials.filter(
        encrypted_credentials=token,
    ).exists():
        return {"status": "unavailable"}

    if not DeploymentAccountDiscoveryState.objects.filter(
        deployment=deployment,
        environment_url=deployment.environment_url,
        installation_id=saved["installation"],
    ).exists():
        return {"status": "unavailable"}

    return result
