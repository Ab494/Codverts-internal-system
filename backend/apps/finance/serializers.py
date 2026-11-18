from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from apps.projects.models import Project

from .models import Invoice, InvoiceItem, Payment


class InvoiceItemSerializer(serializers.ModelSerializer):
    line_total = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = InvoiceItem
        fields = ["id", "description", "module", "quantity", "unit_price", "sort_order", "line_total"]
        read_only_fields = ["id"]


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "invoice",
            "amount",
            "method",
            "reference",
            "paid_on",
            "notes",
            "recorded_by",
            "created_at",
        ]
        read_only_fields = ["id", "recorded_by", "created_at"]

    def validate(self, attrs):
        invoice = attrs.get("invoice") or (self.instance.invoice if self.instance else None)
        amount = attrs.get("amount", self.instance.amount if self.instance else None)
        if invoice is None or amount is None:
            return attrs
        if amount <= 0:
            raise serializers.ValidationError({"amount": "Enter an amount greater than zero."})
        if invoice.status == Invoice.Status.CANCELLED:
            raise serializers.ValidationError({"invoice": "This invoice is cancelled."})
        paid = invoice.amount_paid
        if self.instance and self.instance.invoice_id == invoice.pk:
            paid -= self.instance.amount
        balance = invoice.total - paid
        if balance <= 0:
            raise serializers.ValidationError({"amount": "This invoice is already fully paid."})
        if amount > balance + Decimal("0.005"):
            raise serializers.ValidationError(
                {"amount": f"That is more than the balance due (KES {balance.quantize(Decimal('0.01'))})."}
            )
        return attrs

    def create(self, validated_data):
        user = self.context["request"].user
        payment = Payment.objects.create(recorded_by=user, **validated_data)
        payment.invoice.refresh_status()
        return payment


class InvoiceListSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.name", read_only=True)
    total = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    amount_paid = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    balance_due = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = Invoice
        fields = [
            "id",
            "reference",
            "client",
            "client_name",
            "status",
            "invoice_type",
            "issue_date",
            "due_date",
            "total",
            "amount_paid",
            "balance_due",
        ]


class InvoiceDetailSerializer(serializers.ModelSerializer):
    items = InvoiceItemSerializer(many=True)
    payments = PaymentSerializer(many=True, read_only=True)
    client_name = serializers.CharField(source="client.name", read_only=True)
    client_email = serializers.CharField(source="client.email", read_only=True)
    client_phone = serializers.CharField(source="client.phone", read_only=True)
    client_address = serializers.CharField(source="client.address", read_only=True)
    client_website = serializers.CharField(source="client.website", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True, default="")
    subtotal = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    discount_amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    tax_amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    total = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    amount_paid = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    balance_due = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = Invoice
        fields = [
            "id",
            "client",
            "client_name",
            "client_email",
            "client_phone",
            "client_address",
            "client_website",
            "project",
            "project_name",
            "sales_order",
            "reference",
            "status",
            "invoice_type",
            "issue_date",
            "due_date",
            "tax_percent",
            "discount_percent",
            "notes",
            "items",
            "payments",
            "subtotal",
            "discount_amount",
            "tax_amount",
            "total",
            "amount_paid",
            "balance_due",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "reference", "created_by", "created_at", "updated_at"]

    def create(self, validated_data):
        items_data = validated_data.pop("items")
        user = self.context["request"].user
        invoice = Invoice.objects.create(created_by=user, **validated_data)
        for item_data in items_data:
            InvoiceItem.objects.create(invoice=invoice, **item_data)
        invoice.refresh_status()
        return invoice

    def update(self, instance, validated_data):
        items_data = validated_data.pop("items", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if items_data is not None:
            instance.items.all().delete()
            for item_data in items_data:
                InvoiceItem.objects.create(invoice=instance, **item_data)

        instance.refresh_status()
        return instance


class InvoiceFromProjectSerializer(serializers.Serializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    issue_date = serializers.DateField()
    due_date = serializers.DateField()
    items = InvoiceItemSerializer(many=True)

    def save(self, **kwargs):
        user = self.context["request"].user
        project = self.validated_data["project"]

        with transaction.atomic():
            invoice = Invoice.objects.create(
                client=project.client or _require_client(),
                project=project,
                sales_order=project.sales_order,
                issue_date=self.validated_data["issue_date"],
                due_date=self.validated_data["due_date"],
                created_by=user,
            )
            for item_data in self.validated_data["items"]:
                InvoiceItem.objects.create(invoice=invoice, **item_data)
            invoice.refresh_status()

        return invoice


def _require_client():
    raise serializers.ValidationError(
        {"project": "This system has no client, so an invoice cannot be created from it. Create the invoice from the Invoices page instead."}
    )
