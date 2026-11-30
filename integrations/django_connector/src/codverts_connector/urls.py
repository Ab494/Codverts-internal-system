from django.urls import path

from . import views


urlpatterns = [
    path("v1/health", views.health, name="codverts-connector-health"),
    path("v1/accounts", views.accounts, name="codverts-connector-accounts"),
]
