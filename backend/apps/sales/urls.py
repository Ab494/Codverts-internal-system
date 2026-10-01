from rest_framework.routers import DefaultRouter

from .views import LeadViewSet, OpportunityViewSet, QuotationViewSet, SalesOrderViewSet

router = DefaultRouter()
router.register("leads", LeadViewSet, basename="lead")
router.register("opportunities", OpportunityViewSet, basename="opportunity")
router.register("quotations", QuotationViewSet, basename="quotation")
router.register("sales-orders", SalesOrderViewSet, basename="sales-order")

urlpatterns = router.urls