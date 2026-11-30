"""Mount only on deployments configured for administrator password resets."""

from django.urls import path

from .admin_reset import AdminResetCompleteView, AdminResetConfirmView


urlpatterns = [
    path("confirm/<uidb64>/<token>/", AdminResetConfirmView.as_view(), name="codverts-connector-admin-reset-confirm"),
    path("complete/", AdminResetCompleteView.as_view(), name="codverts-connector-admin-reset-complete"),
]
