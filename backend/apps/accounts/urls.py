from django.urls import path
from rest_framework.routers import DefaultRouter

from .dashboard import DashboardSummaryView
from .views import MeView, RoleViewSet, UserViewSet

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")
router.register("roles", RoleViewSet, basename="role")

urlpatterns = [
    path("auth/me/", MeView.as_view(), name="me"),
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),
] + router.urls