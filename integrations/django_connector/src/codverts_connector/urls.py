from django.urls import path

from . import operations, views


urlpatterns = [
    path("v1/health", views.health, name="codverts-connector-health"),
    path("v1/accounts", views.accounts, name="codverts-connector-accounts"),
    path(
        "v1/accounts/lookup",
        views.account_lookup,
        name="codverts-connector-account-lookup",
    ),
    path(
        "v1/accounts/alternative-lookup",
        views.alternative_account_lookup,
        name="codverts-connector-alternative-account-lookup",
    ),
    path("v1/operations", operations.submit, name="codverts-connector-operations"),
    path("v1/operations/<uuid:operation_id>", operations.detail, name="codverts-connector-operation"),
]
