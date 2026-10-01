from rest_framework.routers import DefaultRouter

from .views import (
    ClientActivityViewSet,
    ClientContactViewSet,
    ClientDocumentViewSet,
    ClientViewSet,
)

router = DefaultRouter()
router.register("clients", ClientViewSet, basename="client")
router.register("client-contacts", ClientContactViewSet, basename="client-contact")
router.register("client-documents", ClientDocumentViewSet, basename="client-document")
router.register("client-activities", ClientActivityViewSet, basename="client-activity")

urlpatterns = router.urls