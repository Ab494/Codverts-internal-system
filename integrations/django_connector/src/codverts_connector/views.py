import json

from django.core import signing
from django.core.exceptions import ValidationError
from django.http import JsonResponse, UnreadablePostError
from django.utils.module_loading import import_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_variables

from .authentication import authenticate, configuration
from .email_lookup import lookup_account, normalize_email
from .alternative_policy import lookup_alternative_admin
from .operations import unique_fields
from .operations import (
    alternative_operations_enabled,
    email_operations_enabled,
    operations_enabled,
    staff_operations_enabled,
)


def authorized_configuration(request):
    config = configuration()
    if request.is_secure() and authenticate(request, config):
        return config
    return None


@never_cache
@require_GET
def health(request):
    config = authorized_configuration(request)
    if config is None:
        return JsonResponse({"code": "unauthorized"}, status=401)
    capabilities = []
    if config.get("adapter"):
        capabilities.append("discover_accounts")
        if callable(getattr(import_string(config["adapter"]), "reset_admins", None)):
            capabilities.append("admin_reset_eligibility")
        if callable(getattr(
            import_string(config["adapter"]),
            "email_lookup_accounts",
            None,
        )):
            capabilities.append("lookup_account_by_email_post")
    if operations_enabled(config):
        if email_operations_enabled(config):
            capabilities.append("send_admin_reset")
        if config.get("enable_direct_password_reset") is True:
            capabilities.append("set_admin_password")
        if alternative_operations_enabled(config):
            capabilities.append("set_alternative_admin_password")
            capabilities.append("lookup_alternative_admin_post")
        if staff_operations_enabled(config):
            capabilities.append("set_staff_access")
    return JsonResponse({"installation_id": config["installation_id"], "version": 1, "capabilities": capabilities})


@never_cache
@require_GET
def accounts(request):
    config = authorized_configuration(request)
    if config is None:
        return JsonResponse({"code": "unauthorized"}, status=401)
    if not config.get("adapter"):
        return JsonResponse({"code": "discovery_disabled"}, status=503)

    # The adapter supplies a scoped queryset. Identifiers returned by the API are strings.
    adapter = import_string(config["adapter"])()
    queryset = adapter.accounts()
    cursor = request.GET.get("cursor")
    search = request.GET.get("search", "").strip()
    if len(search) > 150 or (cursor and len(cursor) > 500):
        return JsonResponse({"code": "invalid_query"}, status=400)
    try:
        limit = int(request.GET.get("limit", "25"))
        if not 1 <= limit <= 100:
            raise ValueError
        if cursor:
            payload = signing.loads(cursor, salt="codverts-connector-accounts-v1", max_age=600)
            if payload["installation"] != config["installation_id"] or payload["search"] != search:
                raise ValueError
            queryset = queryset.filter(pk__gt=queryset.model._meta.pk.to_python(payload["after"]))
    except (signing.BadSignature, KeyError, TypeError, ValidationError, ValueError):
        return JsonResponse({"code": "invalid_query"}, status=400)
    if search:
        queryset = queryset.filter(pk__in=adapter.search(queryset, search).values("pk"))
    users = list(queryset.order_by("pk")[:limit + 1])
    eligible_ids = set()
    if callable(getattr(adapter, "reset_admins", None)):
        eligible_ids = set(adapter.reset_admins().filter(
            pk__in=[user.pk for user in users[:limit]], is_active=True,
        ).values_list("pk", flat=True))
    results = []
    rotation_identity = getattr(adapter, "is_rotation_account", None)
    direct_rotation = config.get("enable_direct_password_reset") is True and operations_enabled(config)
    staff_ids = set()
    if staff_operations_enabled(config) and operations_enabled(config):
        staff_ids = set(adapter.staff_access_accounts().filter(
            pk__in=[user.pk for user in users[:limit]], is_superuser=False,
        ).values_list("pk", flat=True))
    for user in users[:limit]:
        protected = bool(adapter.is_protected(user))
        rotation_account = callable(rotation_identity) and bool(rotation_identity(user))
        results.append({
            "id": str(user.pk),
            "display_name": adapter.display_name(user),
            "login": adapter.login(user),
            "status": adapter.status(user),
            "privileged": bool(adapter.is_privileged(user)),
            "protected": protected,
            "is_rotation_account": rotation_account,
            "can_manage_staff_access": not protected and not rotation_account and user.pk in staff_ids,
            "eligible_admin": (
                not protected and user.pk in eligible_ids and bool(user.email) and user.has_usable_password()
                and (not rotation_account or direct_rotation)
            ),
        })
    next_cursor = None
    if len(users) > limit:
        next_cursor = signing.dumps(
            {"installation": config["installation_id"], "search": search, "after": str(users[limit - 1].pk)},
            salt="codverts-connector-accounts-v1",
        )
    return JsonResponse({"results": results, "next_cursor": next_cursor})


@csrf_exempt
@never_cache
@require_POST
@sensitive_variables("body", "payload", "email")
def account_lookup(request):
    config = configuration()

    if not request.is_secure():
        return JsonResponse({"code": "unauthorized"}, status=401)

    try:
        length = int(request.META.get("CONTENT_LENGTH", "") or 0)

        if not 1 <= length <= 4096:
            raise ValueError

        body = request.read(4097)

        if len(body) != length or request.content_type != "application/json":
            raise ValueError

    except (UnreadablePostError, ValueError):
        return JsonResponse({"code": "invalid_request"}, status=400)

    if not authenticate(request, config, body=body):
        return JsonResponse({"code": "unauthorized"}, status=401)

    if not config.get("adapter"):
        return JsonResponse({"status": "unsupported"})

    try:
        def unique_fields(pairs):
            result = {}

            for key, value in pairs:
                if key in result:
                    raise ValueError

                result[key] = value

            return result

        payload = json.loads(body, object_pairs_hook=unique_fields)

        if not isinstance(payload, dict) or set(payload) != {"email"}:
            raise ValueError

        email = normalize_email(payload["email"])

    except (ValidationError, ValueError, RecursionError):
        return JsonResponse({"code": "invalid_request"}, status=400)

    adapter = import_string(config["adapter"])()

    return JsonResponse(lookup_account(adapter, email))



@csrf_exempt
@never_cache
@require_POST
@sensitive_variables("body", "payload", "email")
def alternative_account_lookup(request):
    import json

    config = configuration()

    if not request.is_secure():
        return JsonResponse({"code": "unauthorized"}, status=401)

    try:
        length = int(request.META.get("CONTENT_LENGTH", "") or 0)

        if not 1 <= length <= 4096:
            raise ValueError

        body = request.read(4097)

        if len(body) != length or request.content_type != "application/json":
            raise ValueError

    except (UnreadablePostError, ValueError):
        return JsonResponse({"code": "invalid_request"}, status=400)

    if not authenticate(request, config, body=body):
        return JsonResponse({"code": "unauthorized"}, status=401)

    if not alternative_operations_enabled(config):
        return JsonResponse({"status": "unsupported"})

    try:
        if request.META.get("QUERY_STRING"):
            raise ValueError

        payload = json.loads(
            body.decode("utf-8"),
            object_pairs_hook=unique_fields,
        )

        if not isinstance(payload, dict) or set(payload) != {"email"}:
            raise ValueError

        email = normalize_email(payload["email"])

    except (ValidationError, ValueError, TypeError, RecursionError):
        return JsonResponse({"code": "invalid_request"}, status=400)

    adapter = import_string(config["adapter"])()

    return JsonResponse(
        lookup_alternative_admin(adapter, email)
    )
