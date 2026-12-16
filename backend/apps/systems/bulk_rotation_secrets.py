import json

from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import ValidationError

from apps.projects.vault import decrypt, encrypt


def rotation_identity(target):
    return {
        "version": 1,
        "purpose": "shared_bulk_administrator_rotation",
        "target_id": str(target.pk),
        "operation_id": str(target.operation_id),
        "account_id": target.account_id,
        "deployment_id": target.account.deployment_id,
        "remote_id": target.remote_id,
        "installation": target.installation,
        "origin": target.origin,
    }


@sensitive_variables()
def encrypt_bulk_password(target, password):
    if not target.remote_id or target.encrypted_password:
        raise ValidationError("Invalid rotation identity.")

    if not isinstance(password, str) or not password:
        raise ValidationError("Invalid rotation password.")

    return encrypt(json.dumps({
        "identity": rotation_identity(target),
        "password": password,
    }, sort_keys=True, separators=(",", ":")))


@sensitive_variables()
def decrypt_bulk_password(target):
    if not target.remote_id or not target.encrypted_password:
        raise ValidationError("No verified password is available.")

    try:
        payload = json.loads(decrypt(target.encrypted_password))
    except (ValueError, TypeError, RecursionError):
        raise ValidationError("Invalid stored password record.") from None

    if (
        not isinstance(payload, dict)
        or set(payload) != {"identity", "password"}
        or payload["identity"] != rotation_identity(target)
        or not isinstance(payload["password"], str)
        or not payload["password"]
    ):
        raise ValidationError("Stored password identity does not match.")

    return payload["password"]
