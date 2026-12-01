import os
from dataclasses import dataclass
from datetime import timedelta

from django.utils import timezone

from .account_management_models import AdminResetDispatch, AdminResetEvent, DeploymentAccountDiscoveryState


@dataclass(frozen=True)
class StagingResetScope:
    deployment_id: str
    environment_url: str
    installation_id: str

    @classmethod
    def configured(cls):
        return cls(
            os.environ.get("CODVERTS_RESET_QUEUE_DEPLOYMENT", ""),
            os.environ.get("CODVERTS_RESET_QUEUE_ORIGIN", ""),
            os.environ.get("CODVERTS_RESET_STAGING_INSTALLATION", ""),
        )

    def matches(self, deployment_id, environment_url, installation_id):
        return (
            bool(self.deployment_id and self.environment_url and self.installation_id)
            and (str(deployment_id), environment_url, installation_id)
            == (self.deployment_id, self.environment_url, self.installation_id)
        )


def enqueue_staging_reset(reset, account, *, direct_scope=None):
    # Called inside the authorization or legacy approval transaction.
    if direct_scope is None and "CODVERTS_RESET_DEPLOYMENTS_FILE" in os.environ:
        return
    scope = direct_scope or StagingResetScope.configured()
    direct = direct_scope is not None
    if scope.deployment_id != str(account.deployment_id):
        return
    binding = DeploymentAccountDiscoveryState.objects.filter(
        deployment_id=account.deployment_id, environment_url=account.deployment.environment_url,
    ).first()
    if binding is None or not scope.matches(account.deployment_id, binding.environment_url, binding.installation_id):
        return
    dispatch = AdminResetDispatch.objects.create(
        request=reset, installation_id=binding.installation_id, environment_url=binding.environment_url,
        remote_id=account.remote_id, remote_status="direct_pending" if direct else "scheduled",
        next_attempt_at=timezone.now() + timedelta(seconds=30 if direct else 0),
    )
    AdminResetEvent.objects.create(request=reset, actor=None, action=dispatch.remote_status)
    return dispatch
