from rest_framework.routers import DefaultRouter

from .views import DeploymentViewSet, ModuleViewSet, SystemViewSet

router = DefaultRouter()
router.register("systems", SystemViewSet, basename="system")
router.register("system-modules", ModuleViewSet, basename="system-module")
router.register("system-deployments", DeploymentViewSet, basename="system-deployment")

urlpatterns = router.urls
