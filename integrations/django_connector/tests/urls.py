from django.http import JsonResponse
from django.urls import include, path


def session_status(request):
    return JsonResponse({"authenticated": request.user.is_authenticated})


urlpatterns = [
    path("session-status/", session_status),
    path("", include("codverts_connector.urls")),
    path("admin-reset/", include("codverts_connector.reset_urls")),
]
