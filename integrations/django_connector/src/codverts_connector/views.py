from django.core import signing
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.utils.module_loading import import_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .authentication import authenticate, configuration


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
    return JsonResponse({
        "installation_id": config["installation_id"], "version": 1,
        "capabilities": ["discover_accounts"] if config.get("adapter") else [],
    })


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
    results = [{
        "id": str(user.pk),
        "display_name": adapter.display_name(user),
        "login": adapter.login(user),
        "status": adapter.status(user),
        "privileged": bool(adapter.is_privileged(user)),
        "protected": bool(adapter.is_protected(user)),
    } for user in users[:limit]]
    next_cursor = None
    if len(users) > limit:
        next_cursor = signing.dumps(
            {"installation": config["installation_id"], "search": search, "after": str(users[limit - 1].pk)},
            salt="codverts-connector-accounts-v1",
        )
    return JsonResponse({"results": results, "next_cursor": next_cursor})
