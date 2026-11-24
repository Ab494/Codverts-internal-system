from rest_framework.routers import DefaultRouter

from .views import InvoiceViewSet, PaymentViewSet, RenewalPlanViewSet

router = DefaultRouter()
router.register("invoices", InvoiceViewSet, basename="invoice")
router.register("payments", PaymentViewSet, basename="payment")
router.register("renewal-plans", RenewalPlanViewSet, basename="renewal-plan")

urlpatterns = router.urls
