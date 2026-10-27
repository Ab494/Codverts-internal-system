import os

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from rest_framework.exceptions import APIException


class SecretsUnavailable(APIException):
    status_code = 503
    default_detail = "Secure password storage is not configured on the server."
    default_code = "secrets_unavailable"


def _fernet():
    key = getattr(settings, "SECRETS_ENCRYPTION_KEY", "") or os.environ.get("SECRETS_ENCRYPTION_KEY", "")
    if not key:
        raise SecretsUnavailable()
    try:
        return Fernet(key.encode() if isinstance(key, str) else key)
    except (ValueError, TypeError):
        raise SecretsUnavailable("The server's encryption key is invalid.")


def encrypt(text):
    return _fernet().encrypt(text.encode()).decode()


def decrypt(token):
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise SecretsUnavailable("Could not decrypt: the encryption key does not match the stored data.")
