from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from apps.accounts.permissions import ModuleRolePermission

from .filters import InvoiceFilter
from .models import Invoice, Payment
from .pagination import InvoicePagination
from .services import refresh_overdue
from .serializers import (
    InvoiceDetailSerializer,
    InvoiceListSerializer,
    PaymentSerializer,
)


class InvoiceViewSet(viewsets.ModelViewSet):
    queryset = Invoice.objects.select_related("client", "project", "sales_order").prefetch_related(
        "items", "payments"
    )
    permission_classes = [ModuleRolePermission]
    module = "finance"
    action_codes = {
        "list": ("finance.access_invoices", "finance.access_payments"),
        "retrieve": ("finance.access_invoices", "finance.access_payments"),
        "create": "finance.create_invoice",
        "update": "finance.edit_invoice",
        "partial_update": "finance.edit_invoice",
        "destroy": "finance.delete_invoice",
        "issue": "finance.edit_invoice",
        "cancel": "finance.edit_invoice",
    }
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

    def perform_destroy(self, instance):
        if instance.status != Invoice.Status.DRAFT:
            raise ValidationError("Only draft invoices can be deleted. Cancel an issued invoice instead.")
        instance.delete()

    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        invoice = self.get_object()
        if invoice.status != Invoice.Status.DRAFT:
            raise ValidationError("Only a draft invoice can be issued.")
        if invoice.total <= 0:
            raise ValidationError("Add at least one line with an amount before issuing.")
        invoice.issue()
        return Response(self.get_serializer(invoice).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        invoice = self.get_object()
        if invoice.status == Invoice.Status.CANCELLED:
            raise ValidationError("This invoice is already cancelled.")
        if invoice.status == Invoice.Status.PAID or invoice.amount_paid > 0:
            raise ValidationError("An invoice with recorded payments cannot be cancelled.")
        invoice.status = Invoice.Status.CANCELLED
        invoice.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(invoice).data)


class PaymentViewSet(viewsets.ModelViewSet):
    queryset = Payment.objects.select_related("invoice", "recorded_by")
    serializer_class = PaymentSerializer
    permission_classes = [ModuleRolePermission]
    module = "finance"
    action_codes = {
        "list": "finance.access_payments",
        "retrieve": "finance.access_payments",
        "create": "finance.record_payment",
        "update": "finance.edit_payment",
        "partial_update": "finance.edit_payment",
        "destroy": "finance.delete_payment",
    }
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["invoice", "method"]

    def perform_destroy(self, instance):
        invoice = instance.invoice
        instance.delete()
        invoice.refresh_status()
