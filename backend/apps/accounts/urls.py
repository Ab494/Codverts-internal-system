from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import MeView, RoleViewSet, UserViewSet

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")
router.register("roles", RoleViewSet, basename="role")

urlpatterns = [
    path("auth/me/", MeView.as_view(), name="me"),
] + router.urls