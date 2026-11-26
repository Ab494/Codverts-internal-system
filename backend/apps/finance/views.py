from django.db import transaction
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from apps.accounts.permissions import ModuleRolePermission

from .access import may_modify, visible_invoices
from .filters import InvoiceFilter
from .models import Invoice, InvoiceItem, Payment, RenewalPlan
from .pagination import InvoicePagination
from .services import add_year, generate_due, generate_renewal, refresh_overdue
from .serializers import (
    InvoiceDetailSerializer,
    InvoiceItemSerializer,
    InvoiceListSerializer,
    PaymentSerializer,
    RenewalPlanSerializer,
)


# Holding any of these lets a user open the invoice list at all (what they see is decided in access.py).
SEE_INVOICES = (
    "finance.access_invoices",
    "finance.access_payments",
    "finance.create_invoice",
    "finance.approve_invoice",
    "finance.cancel_invoice",
    "finance.edit_invoice",
)


class InvoiceViewSet(viewsets.ModelViewSet):
    queryset = Invoice.objects.select_related("client", "project", "sales_order").prefetch_related(
        "items", "payments"
    )
    permission_classes = [ModuleRolePermission]
    module = "finance"
    action_codes = {
        "list": SEE_INVOICES,
        "retrieve": SEE_INVOICES,
        "create": "finance.create_invoice",
        "update": ("finance.edit_invoice", "finance.create_invoice"),
        "partial_update": ("finance.edit_invoice", "finance.create_invoice"),
        "destroy": ("finance.delete_invoice", "finance.create_invoice"),
        "issue": "finance.approve_invoice",
        "cancel": "finance.cancel_invoice",
        "add_item": ("finance.edit_invoice", "finance.create_invoice"),
    }
    # The wider right changes any invoice. A creator may also change their own drafts (see check_object_permissions).
    modify_codes = {
        "update": "finance.edit_invoice",
        "partial_update": "finance.edit_invoice",
        "add_item": "finance.edit_invoice",
        "destroy": "finance.delete_invoice",
    }
    pagination_class = InvoicePagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = InvoiceFilter
    search_fields = ["reference", "client__name"]
    ordering_fields = ["reference", "status", "client__name", "issue_date", "due_date", "created_at"]
    ordering = ["-issue_date"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return queryset
        return visible_invoices(self.request.user, queryset)

    def check_object_permissions(self, request, obj):
        super().check_object_permissions(request, obj)
        wanted = self.modify_codes.get(self.action)
        if wanted and not may_modify(request.user, obj, wanted):
            self.permission_denied(request, message="You can only change your own drafts.")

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
        plan, start, amount = instance.plan, instance.period_start, instance.subtotal
        instance.delete()
        if plan is not None and start is not None:
            # Deleting a draft renewal re-opens its year, so the plan can generate it again.
            with transaction.atomic():
                plan = RenewalPlan.objects.select_for_update().get(pk=plan.pk)
                if plan.next_renewal_date == add_year(start):
                    plan.next_renewal_date = start
                    plan.annual_amount = amount
                    plan.save(update_fields=["next_renewal_date", "annual_amount", "updated_at"])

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

    @action(detail=True, methods=["post"], url_path="items")
    def add_item(self, request, pk=None):
        """Append one line to a draft. An approved invoice is locked: cancel it and create a corrected one."""
        invoice = self.get_object()
        if invoice.status != Invoice.Status.DRAFT:
            raise ValidationError(
                "Items can only be added to a draft. This invoice is approved and locked; "
                "cancel it and create a corrected invoice instead."
            )
        serializer = InvoiceItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data["quantity"] <= 0:
            raise ValidationError({"quantity": "Quantity must be greater than zero."})
        if data["unit_price"] < 0:
            raise ValidationError({"unit_price": "The price cannot be negative."})
        last = invoice.items.order_by("-sort_order").first()
        InvoiceItem.objects.create(
            invoice=invoice,
            description=data["description"],
            module=data.get("module", ""),
            quantity=data["quantity"],
            unit_price=data["unit_price"],
            sort_order=(last.sort_order + 1) if last else 0,
        )
        invoice = self.get_queryset().get(pk=invoice.pk)
        return Response(self.get_serializer(invoice).data, status=201)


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

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return queryset
        return queryset.filter(invoice__in=visible_invoices(self.request.user))

    def perform_destroy(self, instance):
        invoice = instance.invoice
        instance.delete()
        invoice.refresh_status()


class RenewalPlanViewSet(viewsets.ModelViewSet):
    queryset = RenewalPlan.objects.select_related("client", "project", "source_invoice").prefetch_related("invoices")
    serializer_class = RenewalPlanSerializer
    permission_classes = [ModuleRolePermission]
    module = "finance"
    action_codes = {
        "list": ("finance.access_invoices",),
        "retrieve": ("finance.access_invoices",),
        "create": "finance.edit_invoice",
        "update": "finance.edit_invoice",
        "partial_update": "finance.edit_invoice",
        "destroy": "finance.delete_invoice",
        "generate": "finance.edit_invoice",
        "generate_due": "finance.edit_invoice",
    }
    pagination_class = InvoicePagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "client", "project"]
    search_fields = ["name", "client__name"]
    ordering_fields = ["next_renewal_date", "name", "annual_amount", "status"]
    ordering = ["next_renewal_date"]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    def perform_destroy(self, instance):
        if instance.invoices.exists():
            raise ValidationError("This plan has renewal invoices. End it instead of deleting it.")
        instance.delete()

    @action(detail=True, methods=["post"])
    def generate(self, request, pk=None):
        """Generate the next renewal draft now, even before the notice window (up to a year ahead)."""
        plan = self.get_object()
        invoice = generate_renewal(plan.pk, force=True)
        if invoice is None:
            if plan.status != RenewalPlan.Status.ACTIVE:
                raise ValidationError("Only an active plan can generate invoices.")
            raise ValidationError("The next renewal is more than a year away.")
        return Response(InvoiceDetailSerializer(invoice, context={"request": request}).data, status=201)

    @action(detail=False, methods=["post"], url_path="generate-due")
    def generate_due(self, request):
        """Generate every renewal that is inside its notice window."""
        created = generate_due()
        return Response(
            {"generated": [{"id": i.id, "reference": i.reference, "plan": i.plan_id} for i in created]}
        )
