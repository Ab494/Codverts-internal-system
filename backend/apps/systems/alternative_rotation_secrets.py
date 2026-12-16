import json
from datetime import timezone

from django.views.decorators.debug import sensitive_variables

from apps.projects.vault import decrypt, encrypt


class AlternativeRotationBindingError(Exception):
    pass


def operation_identity(target):
    return {
        "version": 1,
        "purpose": "alternative_administrator_rotation",
        "operation_id": str(target.pk),
        "deployment_id": str(target.deployment_id),
        "requester_id": str(target.requester_id),
        "bulk_operation_id": (
            str(target.bulk_operation_id)
            if target.bulk_operation_id is not None
            else None
        ),
        "idempotency_key": str(target.idempotency_key),
        "installation_id": target.installation_id,
        "environment_url": target.environment_url,
        "remote_id": target.remote_id,
        "administrator_email": target.administrator_email,
        "authorized_at": target.authorized_at.astimezone(
            timezone.utc,
        ).isoformat(),
        "reason": target.reason,
    }


@sensitive_variables()
def validate_rotation_password(password):
    if (
        not isinstance(password, str)
        or not 1 <= len(password) <= 256
        or chr(0) in password
    ):
        raise AlternativeRotationBindingError(
            "Invalid rotation password.",
        )

    try:
        password.encode("utf-8")
    except UnicodeError:
        raise AlternativeRotationBindingError(
            "Invalid rotation password.",
        ) from None


@sensitive_variables()
def encrypt_rotation_password(target, password):
    if not target._state.adding or target.encrypted_password:
        raise AlternativeRotationBindingError(
            "An existing operation password cannot be replaced.",
        )

    validate_rotation_password(password)

    payload = {
        "identity": operation_identity(target),
        "password": password,
    }

    return encrypt(json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ))


@sensitive_variables()
def decrypt_rotation_password(target):
    if not target.encrypted_password:
        raise AlternativeRotationBindingError(
            "The operation password is unavailable.",
        )

    try:
        payload = json.loads(
            decrypt(target.encrypted_password),
        )
    except (ValueError, TypeError, RecursionError):
        raise AlternativeRotationBindingError(
            "Invalid encrypted operation payload.",
        ) from None

    if (
        not isinstance(payload, dict)
        or set(payload) != {"identity", "password"}
        or payload["identity"] != operation_identity(target)
    ):
        raise AlternativeRotationBindingError(
            "The encrypted password does not match this operation.",
        )

    password = payload["password"]

    validate_rotation_password(password)

    return password
