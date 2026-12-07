import hashlib
import json
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from apps.audit.models import AuditLog
from apps.projects.vault import decrypt, encrypt

from .account_connector_credentials import encrypt_enrollment
from .account_discovery import DiscoveryError, parse_origin
from .account_enrollment import enroll_deployment, save_deployment_enrollment
from .account_management_models import DeploymentAccountDiscoveryState, DeploymentConnectionCode, DeploymentConnectorCredentials
from .models import Deployment

CODE_LIFETIME = timedelta(minutes=15)
CODE_PREFIX = "cops_"


def code_digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


@transaction.atomic
@sensitive_variables()
def issue_connection_code(deployment_id, values, *, actor=None):
    deployment = Deployment.objects.select_for_update().get(pk=deployment_id, status=Deployment.Status.ACTIVE)
    if DeploymentAccountDiscoveryState.objects.filter(deployment=deployment).exclude(
        environment_url=deployment.environment_url, installation_id=values["installation"],
    ).exists():
        raise DiscoveryError("The deployment is already bound to a different connector identity.")
    enroll_deployment(deployment, validate_only=True, **values)
    code = CODE_PREFIX + secrets.token_urlsafe(32)
    expires_at = timezone.now() + CODE_LIFETIME
    DeploymentConnectionCode.objects.update_or_create(
        deployment=deployment,
        defaults={
            "digest": code_digest(code),
            "encrypted_credentials": encrypt_enrollment(deployment, values),
            "expires_at": expires_at,
        },
    )
    AuditLog.objects.create(
        actor=actor, action=AuditLog.Action.CREATE,
        model_label="systems.DeploymentConnectionCode",
        object_id=str(deployment.pk),
        object_repr="Deployment connection code issued",
        changes={"deployment_id": deployment.pk},
    )
    return code, expires_at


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


def already_connected(deployment):
    return (
        DeploymentConnectorCredentials.objects.filter(deployment=deployment).exists()
        or DeploymentAccountDiscoveryState.objects.filter(deployment=deployment).exists()
    )


@transaction.atomic
@sensitive_variables()
def issue_registration_token(deployment_id, *, actor, allow_password_changes):
    deployment = Deployment.objects.select_for_update().get(pk=deployment_id, status=Deployment.Status.ACTIVE)
    if already_connected(deployment):
        raise DiscoveryError("This system already has a connection history. Use the existing connection settings.")
    parse_origin(deployment.environment_url)
    token = "cops_install_" + secrets.token_urlsafe(32)
    expires_at = timezone.now() + CODE_LIFETIME
    DeploymentConnectionCode.objects.update_or_create(
        deployment=deployment,
        defaults={
            "digest": code_digest(token),
            "encrypted_credentials": encrypt(json.dumps({
                "deployment_id": deployment.pk,
                "environment_url": deployment.environment_url,
                "allow_password_changes": allow_password_changes,
                "issuer": actor.pk,
            })),
            "expires_at": expires_at,
        },
    )
    AuditLog.objects.create(
        actor=actor, action=AuditLog.Action.CREATE,
        model_label="systems.DeploymentConnectionCode", object_id=str(deployment.pk),
        object_repr="Connector installer token issued",
        changes={"deployment_id": deployment.pk, "allow_password_changes": allow_password_changes},
    )
    return token, expires_at


@transaction.atomic
@sensitive_variables()
def register_connector(deployment_id, token, values):
    from django.contrib.auth import get_user_model
    from .account_management import has_full_account_access

    invalid = "The installer token is invalid, expired, or already used."
    deployment = Deployment.objects.select_for_update().filter(
        pk=deployment_id, status=Deployment.Status.ACTIVE,
    ).order_by("pk").first()
    if not deployment:
        raise DiscoveryError(invalid)
    entry = DeploymentConnectionCode.objects.select_for_update().filter(deployment=deployment).first()
    if not entry or entry.expires_at <= timezone.now() or not secrets.compare_digest(entry.digest, code_digest(token)):
        raise DiscoveryError(invalid)
    scope = json.loads(decrypt(entry.encrypted_credentials))
    if (
        scope["deployment_id"] != deployment.pk
        or scope["environment_url"] != deployment.environment_url
        or already_connected(deployment)
    ):
        raise DiscoveryError(invalid)
    issuer = get_user_model().objects.filter(pk=scope["issuer"], is_active=True).first()
    if issuer is None or not has_full_account_access(issuer):
        raise DiscoveryError(invalid)
    if bool(values.get("reset_key_id")) and not scope["allow_password_changes"]:
        raise DiscoveryError("This installer token authorizes account discovery only.")
    count = save_deployment_enrollment(
        deployment,
        actor=issuer,
        check_only=False,
        require_shared_admin=bool(values.get("reset_key_id")),
        **values,
    )
    AuditLog.objects.create(
        actor=issuer, action=AuditLog.Action.CREATE,
        model_label="systems.DeploymentConnectionCode", object_id=str(deployment.pk),
        object_repr="Connector registered with installer token",
        changes={"deployment_id": deployment.pk},
    )
    entry.delete()
    return deployment, count
