import json

from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import ValidationError

from apps.projects.vault import decrypt, encrypt


def dispatch_identity(dispatch):
    return {
        "version": 1,
        "purpose": "shared_administrator_rotation",
        "operation_id": str(dispatch.request_id),
        "deployment_id": str(dispatch.request.account.deployment_id),
        "account_id": str(dispatch.request.account_id),
        "remote_id": dispatch.remote_id,
        "installation_id": dispatch.installation_id,
        "environment_url": dispatch.environment_url,
    }


@sensitive_variables()
def encrypt_dispatch_password(dispatch, password):
    if dispatch.encrypted_password:
        raise ValidationError("The operation password already exists.")

    return encrypt(json.dumps({
        "identity": dispatch_identity(dispatch),
        "password": password,
    }, sort_keys=True, separators=(",", ":")))


@sensitive_variables()
def decrypt_dispatch_password(dispatch):
    if dispatch.remote_status != "password_changed":
        raise ValidationError("The password change has not been confirmed.")

    if not dispatch.encrypted_password:
        raise ValidationError("No stored password is available.")

    try:
        payload = json.loads(decrypt(dispatch.encrypted_password))
    except (ValueError, TypeError, RecursionError):
        raise ValidationError("Invalid encrypted password record.") from None

    if (
        not isinstance(payload, dict)
        or set(payload) != {"identity", "password"}
        or payload["identity"] != dispatch_identity(dispatch)
        or not isinstance(payload["password"], str)
        or not payload["password"]
    ):
        raise ValidationError("The stored password does not match this operation.")

    return payload["password"]
