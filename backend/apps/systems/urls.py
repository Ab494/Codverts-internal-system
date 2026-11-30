from rest_framework.routers import DefaultRouter

from .account_management import AccountManagementViewSet, AdminResetRequestViewSet
from .views import DeploymentViewSet, ModuleViewSet, SystemViewSet

router = DefaultRouter()
router.register("systems", SystemViewSet, basename="system")
router.register("system-modules", ModuleViewSet, basename="system-module")
router.register("system-deployments", DeploymentViewSet, basename="system-deployment")
router.register("admin-reset-requests", AdminResetRequestViewSet, basename="admin-reset-request")
router.register("account-management", AccountManagementViewSet, basename="account-management")

urlpatterns = router.urls
