import json
import time
from uuid import UUID

from django.apps import apps
from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse, UnreadablePostError
from django.utils import timezone
from django.utils.module_loading import import_string
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.debug import sensitive_variables

from .admin_reset import eligible_admin
from .alternative_policy import eligible_alternative_admin
from .email_lookup import normalize_email
from .authentication import authenticate, configuration
from .models import AdminResetOperation


MAX_BODY_BYTES = 4096
MAX_QUEUE_AGE = 300
UNCERTAIN_AFTER = 120
STAFF_RESULTS = {
    False: ("access_suspended", "suspend_ineligible"),
    True: ("access_restored", "restore_ineligible"),
}
STAFF_STATES = set().union(*STAFF_RESULTS.values())


def receipt(operation):
    state = operation.status
    if state == AdminResetOperation.Status.PROCESSING and (
        operation.claimed_epoch is None or operation.claimed_epoch <= int(time.time()) - UNCERTAIN_AFTER
    ):
        state = AdminResetOperation.Status.NEEDS_REVIEW
    result = {"id": str(operation.operation_id), "status": state}

    if operation.action == "set_alternative_admin_password":
        result.update({
            "action": operation.action,
            "account_id": operation.remote_id,
            "email": operation.expected_email,
        })

    return result


def operations_enabled(config):
    adapter = config.get("adapter")
    reset_keys = config.get("reset_keys")
    read_keys = config.get("keys", {})
    return bool(
        (config.get("enable_direct_password_reset") is True or email_operations_enabled(config) or staff_operations_enabled(config))
        and adapter and callable(getattr(import_string(adapter), "reset_admins", None))
        and isinstance(reset_keys, dict) and reset_keys
        and not reset_keys.keys() & read_keys.keys()
        and not set(reset_keys.values()) & set(read_keys.values())
    )


def alternative_operations_enabled(config):
    if (
        config.get("enable_alternative_password_reset") is not True
        or config.get("enable_direct_password_reset") is not True
        or not operations_enabled(config)
    ):
        return False

    adapter = import_string(config["adapter"])()

    return (
        not getattr(adapter, "discovery_only", True)
        and bool(getattr(adapter, "alternative_rotation_policy", {}))
        and callable(getattr(adapter, "alternative_identity_accounts", None))
        and callable(getattr(adapter, "is_alternative_rotation_account", None))
    )


def unique_fields(pairs):
    result = {}

    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value

    return result


def email_operations_enabled(config):
    return config.get("enable_reset_operations") is True and bool(config.get("reset_origin"))


def staff_operations_enabled(config):
    return (
        config.get("enable_staff_access") is True and bool(config.get("adapter"))
        and apps.is_installed("django.contrib.sessions")
        and settings.SESSION_ENGINE == "django.contrib.sessions.backends.db"
        and callable(getattr(import_string(config["adapter"]), "staff_access_accounts", None))
    )


@csrf_exempt
@never_cache
@require_POST
@sensitive_variables("body", "payload", "password")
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
        if request.META.get("QUERY_STRING"):
            raise ValueError

        payload = json.loads(
            body.decode("utf-8"),
            object_pairs_hook=unique_fields,
        )
        if not isinstance(payload, dict):
            raise ValueError
        alternative = payload.get("action") == "set_alternative_admin_password"
        direct = payload.get("action") == "set_admin_password" or alternative
        staff_access = payload.get("action") == "set_staff_access"
        expected = {"id", "action", "account_id"}
        if direct:
            expected.add("password")

            if alternative:
                expected.add("email")

                if not alternative_operations_enabled(config):
                    return JsonResponse({"code": "unauthorized"}, status=401)
            if config.get("enable_direct_password_reset") is not True:
                return JsonResponse({"code": "unauthorized"}, status=401)
        elif staff_access:
            expected.add("enabled")
            if not staff_operations_enabled(config):
                return JsonResponse({"code": "unauthorized"}, status=401)
        elif not email_operations_enabled(config):
            return JsonResponse({"code": "unauthorized"}, status=401)
        if set(payload) != expected:
            raise ValueError
        operation_id = UUID(payload["id"])
        remote_id = payload["account_id"]
        if (
            (not (direct or staff_access) and payload["action"] != "send_admin_reset") or not isinstance(remote_id, str)
            or not 1 <= len(remote_id) <= 255 or any(ord(char) < 32 for char in remote_id)
        ):
            raise ValueError
    except (AttributeError, TypeError, ValueError, RecursionError):
        return JsonResponse({"code": "invalid_request"}, status=400)

    operations = AdminResetOperation.objects.filter(installation_id=config["installation_id"])
    if staff_access:
        if type(payload["enabled"]) is not bool:
            return JsonResponse({"code": "invalid_request"}, status=400)
        return set_staff_access(operations, config, operation_id, remote_id, payload["enabled"])
    if direct:
        password = payload["password"]
        if (not isinstance(password, str) or not 1 <= len(password) <= 256
                or any(char == "\x00" or 0xD800 <= ord(char) <= 0xDFFF for char in password)):
            return JsonResponse({"code": "invalid_request"}, status=400)
        if alternative:
            try:
                email = normalize_email(payload["email"])
            except ValidationError:
                return JsonResponse({"code": "invalid_request"}, status=400)

            return set_alternative_admin_password(
                operations, config, operation_id,
                remote_id, email, password,
            )

        return set_admin_password(
            operations, config["installation_id"],
            operation_id, remote_id, password,
        )
    existing = operations.filter(operation_id=operation_id).first()
    if existing is not None:
        if (
            existing.remote_id != remote_id
            or existing.status in STAFF_STATES
            or existing.action == "set_alternative_admin_password"
        ):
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
    if (
        operation.remote_id != remote_id
        or operation.status in STAFF_STATES
        or operation.action == "set_alternative_admin_password"
    ):
        return JsonResponse({"code": "operation_conflict"}, status=409)
    return JsonResponse(receipt(operation), status=202 if created and eligible else 200)


@sensitive_variables("password")
@transaction.atomic
def set_admin_password(operations, installation_id, operation_id, remote_id, password):
    now = int(time.time())
    operation, created = operations.get_or_create(operation_id=operation_id, defaults={
        "installation_id": installation_id, "remote_id": remote_id,
        "status": AdminResetOperation.Status.PASSWORD_REJECTED, "created_epoch": now, "finished_epoch": now,
    })
    if (
        operation.remote_id != remote_id
        or operation.status in STAFF_STATES
        or operation.action == "set_alternative_admin_password"
    ):
        return JsonResponse({"code": "operation_conflict"}, status=409)
    if created:
        user = eligible_admin(remote_id, lock=True)
        if user is None:
            operation.status = AdminResetOperation.Status.TARGET_INELIGIBLE
        else:
            try:
                validate_password(password, user)
            except ValidationError:
                return JsonResponse(receipt(operation))
            user.set_password(password)
            user.save(update_fields=["password"])
            operation.status = AdminResetOperation.Status.PASSWORD_CHANGED
        operation.save(update_fields=["status"])
    return JsonResponse(receipt(operation))


@sensitive_variables("password")
@transaction.atomic
def set_alternative_admin_password(
    operations, config, operation_id, remote_id, email, password,
):
    action = "set_alternative_admin_password"
    now = int(time.time())

    operation, created = operations.get_or_create(
        operation_id=operation_id,
        defaults={
            "installation_id": config["installation_id"],
            "remote_id": remote_id,
            "action": action,
            "expected_email": email,
            "status": AdminResetOperation.Status.PASSWORD_REJECTED,
            "created_epoch": now,
            "finished_epoch": now,
        },
    )

    if (
        operation.action != action
        or operation.remote_id != remote_id
        or operation.expected_email != email
    ):
        return JsonResponse({"code": "operation_conflict"}, status=409)

    if not created:
        return JsonResponse(receipt(operation))

    adapter = import_string(config["adapter"])()

    user = eligible_alternative_admin(
        adapter, remote_id, email, lock=True,
    )

    if user is None:
        operation.status = AdminResetOperation.Status.TARGET_INELIGIBLE
    else:
        try:
            validate_password(password, user)
        except ValidationError:
            return JsonResponse(receipt(operation))

        user.set_password(password)
        user.save(update_fields=["password"])

        operation.status = AdminResetOperation.Status.PASSWORD_CHANGED

    operation.save(update_fields=["status"])

    return JsonResponse(receipt(operation))


@transaction.atomic
def set_staff_access(operations, config, operation_id, remote_id, enabled):
    from django.contrib.sessions.models import Session

    success, ineligible = STAFF_RESULTS[enabled]
    now = int(time.time())
    operation, created = operations.get_or_create(operation_id=operation_id, defaults={
        "installation_id": config["installation_id"], "remote_id": remote_id,
        "status": ineligible, "created_epoch": now, "finished_epoch": now,
    })
    if operation.remote_id != remote_id or operation.status not in (success, ineligible):
        return JsonResponse({"code": "operation_conflict"}, status=409)
    if not created:
        return JsonResponse(receipt(operation))
    adapter = import_string(config["adapter"])()
    try:
        account = adapter.staff_access_accounts().select_for_update().filter(pk=remote_id).first()
    except (ValidationError, ValueError, TypeError):
        account = None
    if account and not account.is_superuser and not adapter.is_protected(account):
        # Remove existing database sessions before restoring access as well.
        sessions = [
            session.session_key
            for session in Session.objects.filter(expire_date__gt=timezone.now()).iterator()
            if session.get_decoded().get(SESSION_KEY) == str(account.pk)
        ]
        Session.objects.filter(session_key__in=sessions).delete()
        account.is_active = enabled
        account.save(update_fields=["is_active"])
        operation.status = success
        operation.save(update_fields=["status"])
    return JsonResponse(receipt(operation))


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
