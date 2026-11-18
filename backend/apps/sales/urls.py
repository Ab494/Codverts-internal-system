from rest_framework.routers import DefaultRouter

from .views import QuotationViewSet, SalesOrderViewSet

router = DefaultRouter()
router.register("quotations", QuotationViewSet, basename="quotation")
router.register("sales-orders", SalesOrderViewSet, basename="sales-order")

urlpatterns = router.urls
