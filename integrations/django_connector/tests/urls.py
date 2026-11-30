from django.urls import include, path

urlpatterns = [
    path("", include("codverts_connector.urls")),
    path("admin-reset/", include("codverts_connector.reset_urls")),
]
