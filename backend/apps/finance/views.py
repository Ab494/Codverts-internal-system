from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from apps.accounts.permissions import ModuleRolePermission
from rest_framework.response import Response

from .filters import InvoiceFilter
from .models import Invoice, Payment
from .pagination import InvoicePagination
from .services import refresh_overdue
from .serializers import (
    InvoiceDetailSerializer,
    InvoiceFromProjectSerializer,
    InvoiceListSerializer,
    PaymentSerializer,
)


class InvoiceViewSet(viewsets.ModelViewSet):
    queryset = Invoice.objects.select_related("client", "project", "sales_order").prefetch_related(
        "items", "payments"
    )
    permission_classes = [ModuleRolePermission]
    module = "finance"
    pagination_class = InvoicePagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = InvoiceFilter
    search_fields = ["reference", "client__name"]
    ordering_fields = ["reference", "status", "client__name", "issue_date", "due_date", "created_at"]
    ordering = ["-issue_date"]

    # Statuses are recalculated when an invoice is saved, so catch invoices that
    # simply passed their due date before anyone reads them.
    def list(self, request, *args, **kwargs):
        refresh_overdue()
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        refresh_overdue()
        return super().retrieve(request, *args, **kwargs)

    def get_serializer_class(self):
        if self.action == "list":
            return InvoiceListSerializer
        return InvoiceDetailSerializer

    @action(detail=False, methods=["post"], url_path="from-project")
    def from_project(self, request):
        serializer = InvoiceFromProjectSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        invoice = serializer.save()
        return Response(
            InvoiceDetailSerializer(invoice, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class PaymentViewSet(viewsets.ModelViewSet):
    queryset = Payment.objects.select_related("invoice", "recorded_by")
    serializer_class = PaymentSerializer
    permission_classes = [ModuleRolePermission]
    module = "finance"
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["invoice", "method"]

    def perform_destroy(self, instance):
        invoice = instance.invoice
        instance.delete()
        invoice.refresh_status()
