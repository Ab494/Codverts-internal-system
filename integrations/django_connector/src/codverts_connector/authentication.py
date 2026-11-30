import hashlib
import hmac
import re
import time
from datetime import datetime, timezone

from django.conf import settings
from django.db import IntegrityError, transaction

from .models import RequestNonce


WINDOW = 60
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,80}", re.ASCII)
NONCE = re.compile(r"[0-9a-f]{32}", re.ASCII)
SIGNATURE = re.compile(r"[0-9a-f]{64}", re.ASCII)


def signature(secret, *, installation, key_id, method, target, timestamp, nonce, body=None):
    # Each input is constrained by the protocol. The request target includes the encoded query.
    message = "\n".join(("codverts-connector-v1", installation, key_id, method, target, timestamp, nonce))
    if body is not None:
        message += "\n" + hashlib.sha256(body).hexdigest()
    return hmac.digest(secret, message.encode("utf-8"), "sha256").hex()


def nonce_timestamp(epoch):
    value = datetime.fromtimestamp(epoch, tz=timezone.utc)
    # Store UTC even when the target application uses naive datetimes.
    return value if settings.USE_TZ else value.replace(tzinfo=None)


def authenticate(request, configuration, *, key_group="keys", body=None):
    installation = configuration.get("installation_id", "")
    key_id = request.headers.get("X-Codverts-Key", "")
    timestamp = request.headers.get("X-Codverts-Timestamp", "")
    nonce = request.headers.get("X-Codverts-Nonce", "")
    presented = request.headers.get("X-Codverts-Signature", "")
    if not (
        IDENTIFIER.fullmatch(installation) and IDENTIFIER.fullmatch(key_id)
        and re.fullmatch(r"[0-9]{10}", timestamp, re.ASCII)
        and NONCE.fullmatch(nonce) and SIGNATURE.fullmatch(presented)
    ):
        return False
    issued = int(timestamp)
    if abs(int(time.time()) - issued) > WINDOW:
        return False
    configured = configuration.get(key_group, {}).get(key_id, "")
    if not isinstance(configured, str) or not SIGNATURE.fullmatch(configured):
        return False
    expected = signature(
        bytes.fromhex(configured), installation=installation, key_id=key_id, method=request.method,
        target=request.get_full_path(), timestamp=timestamp, nonce=nonce, body=body,
    )
    if not hmac.compare_digest(presented, expected):
        return False
    fingerprint = hashlib.sha256(f"{installation}\n{key_id}\n{nonce}".encode()).hexdigest()
    expires_at = nonce_timestamp(issued + WINDOW + 1)
    try:
        with transaction.atomic():
            RequestNonce.objects.create(fingerprint=fingerprint, expires_at=expires_at)
    except IntegrityError:
        return False
    return True


def configuration():
    return getattr(settings, "CODVERTS_CONNECTOR", {})
