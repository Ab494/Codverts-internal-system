import hashlib
import json
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from apps.audit.models import AuditLog
from apps.projects.vault import decrypt

from .account_connector_credentials import encrypt_enrollment
from .account_discovery import DiscoveryError
from .account_enrollment import enroll_deployment, save_deployment_enrollment
from .account_management_models import DeploymentAccountDiscoveryState, DeploymentConnectionCode
from .models import Deployment

CODE_LIFETIME = timedelta(minutes=15)
CODE_PREFIX = "cops_"


def code_digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


@transaction.atomic
@sensitive_variables()
def issue_connection_code(deployment_id, values):
    deployment = Deployment.objects.select_for_update().get(pk=deployment_id, status=Deployment.Status.ACTIVE)
    if DeploymentAccountDiscoveryState.objects.filter(deployment=deployment).exclude(
        environment_url=deployment.environment_url, installation_id=values["installation"],
    ).exists():
        raise DiscoveryError("The deployment is already bound to a different connector identity.")
    enroll_deployment(deployment, validate_only=True, **values)
    code = CODE_PREFIX + secrets.token_urlsafe(32)
    DeploymentConnectionCode.objects.update_or_create(
        deployment=deployment,
        defaults={
            "digest": code_digest(code),
            "encrypted_credentials": encrypt_enrollment(deployment, values),
            "expires_at": timezone.now() + CODE_LIFETIME,
        },
    )
    AuditLog.objects.create(
        action=AuditLog.Action.CREATE,
        model_label="systems.DeploymentConnectionCode",
        object_id=str(deployment.pk),
        object_repr="Deployment connection code issued",
        changes={"deployment_id": deployment.pk},
    )
    return code


@transaction.atomic
@sensitive_variables()
def redeem_connection_code(deployment_id, code, *, actor):
    deployment = Deployment.objects.select_for_update().filter(
        pk=deployment_id, status=Deployment.Status.ACTIVE,
    ).order_by("pk").first()
    invalid = "This connection code is invalid or expired. Request a new code for this system."
    if not deployment:
        raise DiscoveryError(invalid)
    entry = DeploymentConnectionCode.objects.select_for_update().filter(deployment=deployment).first()
    if not entry or entry.expires_at <= timezone.now() or not secrets.compare_digest(entry.digest, code_digest(code)):
        raise DiscoveryError(invalid)
    values = json.loads(decrypt(entry.encrypted_credentials))
    if values.pop("deployment_id") != deployment.pk or values.pop("environment_url") != deployment.environment_url:
        raise DiscoveryError(invalid)
    count = save_deployment_enrollment(deployment, actor=actor, check_only=False, **values)
    entry.delete()
    return count, bool(values.get("reset_key_id"))
