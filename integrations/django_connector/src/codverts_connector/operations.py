import json
import time
from uuid import UUID

from django.http import JsonResponse, UnreadablePostError
from django.utils.module_loading import import_string
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .admin_reset import eligible_admin
from .authentication import authenticate, configuration
from .models import AdminResetOperation


MAX_BODY_BYTES = 4096
MAX_QUEUE_AGE = 300
UNCERTAIN_AFTER = 120


def receipt(operation):
    state = operation.status
    if state == AdminResetOperation.Status.PROCESSING and (
        operation.claimed_epoch is None or operation.claimed_epoch <= int(time.time()) - UNCERTAIN_AFTER
    ):
        state = AdminResetOperation.Status.NEEDS_REVIEW
    return {"id": str(operation.operation_id), "status": state}


def operations_enabled(config):
    adapter = config.get("adapter")
    reset_keys = config.get("reset_keys")
    read_keys = config.get("keys", {})
    return bool(
        config.get("enable_reset_operations") is True and config.get("reset_origin")
        and adapter and callable(getattr(import_string(adapter), "reset_admins", None))
        and isinstance(reset_keys, dict) and reset_keys
        and not reset_keys.keys() & read_keys.keys()
        and not set(reset_keys.values()) & set(read_keys.values())
    )


@csrf_exempt
@never_cache
@require_POST
def submit(request):
    config = configuration()
    if not request.is_secure() or not operations_enabled(config):
        return JsonResponse({"code": "unauthorized"}, status=401)
    try:
        length = int(request.META.get("CONTENT_LENGTH", "") or 0)
        if not 1 <= length <= MAX_BODY_BYTES:
            raise ValueError
        body = request.read(MAX_BODY_BYTES + 1)
        if len(body) != length or request.content_type != "application/json":
            raise ValueError
    except (UnreadablePostError, ValueError):
        return JsonResponse({"code": "invalid_request"}, status=400)
    if not authenticate(request, config, key_group="reset_keys", body=body):
        return JsonResponse({"code": "unauthorized"}, status=401)
    try:
        payload = json.loads(body)
        if not isinstance(payload, dict) or set(payload) != {"id", "action", "account_id"}:
            raise ValueError
        operation_id = UUID(payload["id"])
        remote_id = payload["account_id"]
        if (
            payload["action"] != "send_admin_reset" or not isinstance(remote_id, str)
            or not 1 <= len(remote_id) <= 255 or any(ord(char) < 32 for char in remote_id)
        ):
            raise ValueError
    except (AttributeError, TypeError, ValueError):
        return JsonResponse({"code": "invalid_request"}, status=400)

    operations = AdminResetOperation.objects.filter(installation_id=config["installation_id"])
    existing = operations.filter(operation_id=operation_id).first()
    if existing is not None:
        if existing.remote_id != remote_id:
            return JsonResponse({"code": "operation_conflict"}, status=409)
        return JsonResponse(receipt(existing))
    eligible = eligible_admin(remote_id) is not None
    operation, created = operations.get_or_create(
        operation_id=operation_id,
        defaults={
            "installation_id": config["installation_id"], "remote_id": remote_id,
            "status": AdminResetOperation.Status.QUEUED if eligible else AdminResetOperation.Status.TARGET_INELIGIBLE,
            "created_epoch": int(time.time()),
        },
    )
    if operation.remote_id != remote_id:
        return JsonResponse({"code": "operation_conflict"}, status=409)
    return JsonResponse(receipt(operation), status=202 if created and eligible else 200)


@never_cache
@require_GET
def detail(request, operation_id):
    config = configuration()
    if not (
        request.is_secure() and operations_enabled(config) and authenticate(request, config, key_group="reset_keys")
    ):
        return JsonResponse({"code": "unauthorized"}, status=401)
    operation = AdminResetOperation.objects.filter(
        installation_id=config["installation_id"], operation_id=operation_id,
    ).first()
    if operation is None:
        return JsonResponse({"code": "operation_not_found"}, status=404)
    return JsonResponse(receipt(operation))
