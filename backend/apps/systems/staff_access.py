from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.models import AuditLog

from .account_discovery import ConnectorAuthorizationError, DiscoveryError
from .account_management_models import DeploymentAccountDiscoveryState, ManagedDeploymentAccount, StaffAccessOperation
from .account_reset_dispatch import STAFF_OUTCOMES, direct_reset_client
from .models import Deployment
from .rotation_concurrency import (
    lock_rotation_deployments,
    ensure_no_alternative_rotation,
)


def change_staff_access(deployment, actor, *, account, operation_id, enabled, reason):
    with transaction.atomic():
        deployment = lock_rotation_deployments(
            [deployment.pk],
        )[deployment.pk]

        target = ManagedDeploymentAccount.objects.select_for_update().filter(deployment=deployment, pk=account).first()
        if target is None:
            raise ValidationError("The account is not available on this deployment.")
        existing = StaffAccessOperation.objects.filter(pk=operation_id).first()
        if existing and (existing.account_id != target.pk or existing.enabled != enabled or existing.actor_id != actor.pk
                         or (reason and existing.reason != reason)):
            raise ValidationError("This operation ID is already in use.")
        if existing and existing.outcome != "pending":
            return existing
        pending = existing or StaffAccessOperation.objects.filter(account=target, outcome="pending").first()
        if pending and pending.enabled != enabled:
            raise ValidationError("Check the previous access change before starting another one.")

        binding = DeploymentAccountDiscoveryState.objects.filter(
            deployment=deployment, environment_url=deployment.environment_url,
        ).first()
        try:
            client = direct_reset_client(deployment)
        except DiscoveryError:
            client = None
        if binding is None or client is None or client.installation != binding.installation_id:
            raise ValidationError("This deployment is not configured for staff access changes.")
        if pending:
            if (pending.environment_url, pending.installation_id, pending.remote_id) != (
                binding.environment_url, binding.installation_id, target.remote_id,
            ):
                raise ValidationError("The verified connector changed. Review the original operation.")
        else:
            ensure_no_alternative_rotation([deployment.pk])

            if not reason:
                raise ValidationError("Enter a reason for changing account access.")
            if (
                deployment.status != Deployment.Status.ACTIVE
                or not target.can_manage_staff_access or target.protected or target.is_rotation_account
                or target.verified_at < timezone.now() - timedelta(hours=1)
            ):
                raise ValidationError("This account is not verified for staff access changes.")
            if target.enabled == enabled:
                raise ValidationError("The account already has the requested access state.")
        operation = pending
        if operation is None:
            operation, created = StaffAccessOperation.objects.get_or_create(
                pk=operation_id, defaults={
                    "account": target, "actor": actor, "enabled": enabled, "reason": reason,
                    "environment_url": binding.environment_url, "installation_id": binding.installation_id,
                    "remote_id": target.remote_id,
                },
            )
            if not created:
                raise ValidationError("This operation ID is already in use.")
            audit_access(operation, AuditLog.Action.CREATE)

    try:
        if pending:
            outcome = client.get_receipt(operation.pk, states=STAFF_OUTCOMES[enabled])
        else:
            outcome = client.set_staff_access(operation.pk, operation.remote_id, enabled)
    except ConnectorAuthorizationError:
        outcome = None if pending else "access_rejected"
    except DiscoveryError:
        outcome = None
    return record_access_outcome(operation, outcome) if outcome else operation


@transaction.atomic
def record_access_outcome(operation, outcome):
    target = ManagedDeploymentAccount.objects.select_for_update().get(pk=operation.account_id)
    current = StaffAccessOperation.objects.select_for_update().get(pk=operation.pk)
    if current.outcome == "pending":
        current.outcome = outcome
        current.save(update_fields=["outcome"])
        if outcome in {"access_suspended", "access_restored"} and target.remote_id == current.remote_id:
            verified = DeploymentAccountDiscoveryState.objects.filter(
                deployment_id=target.deployment_id, deployment__environment_url=current.environment_url,
                environment_url=current.environment_url, installation_id=current.installation_id,
            ).exists()
            if verified:
                target.enabled = current.enabled
                target.save(update_fields=["enabled"])
        audit_access(current, AuditLog.Action.UPDATE)
    return current


def audit_access(operation, action):
    AuditLog.objects.create(
        actor=operation.actor, action=action, model_label="systems.StaffAccessOperation",
        object_id=str(operation.pk), object_repr=f"Staff access for account #{operation.account_id}",
        changes={"account_id": operation.account_id, "enabled": operation.enabled, "outcome": operation.outcome},
    )
