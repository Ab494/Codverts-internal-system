from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from apps.accounts.permissions import has_code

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
        if invoice.status == Invoice.Status.DRAFT:
            raise serializers.ValidationError({"invoice": "Issue this invoice before recording payments."})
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
    items = InvoiceItemSerializer(many=True, allow_empty=False)
    issue = serializers.BooleanField(write_only=True, required=False, default=False)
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
            "issue",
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
        read_only_fields = ["id", "reference", "status", "created_by", "created_at", "updated_at"]

    LOCKED_ONCE_ISSUED = ("client", "tax_percent", "discount_percent", "issue_date", "invoice_type")

    def validate(self, attrs):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        instance = self.instance

        if attrs.get("issue"):
            if instance is not None:
                raise serializers.ValidationError({"issue": "Use the issue action on an existing invoice."})
            if not (user and has_code(user, "finance.edit_invoice")):
                raise serializers.ValidationError({"issue": "Your role cannot issue invoices."})
            total = sum(
                (i["quantity"] * i["unit_price"] for i in attrs.get("items", [])), Decimal("0")
            )
            if total <= 0:
                raise serializers.ValidationError({"issue": "Add at least one line with an amount before issuing."})

        if instance is not None:
            if instance.status == Invoice.Status.CANCELLED:
                raise serializers.ValidationError("A cancelled invoice cannot be edited.")
            if instance.status != Invoice.Status.DRAFT:
                if "items" in attrs:
                    raise serializers.ValidationError(
                        {"items": "The lines of an issued invoice cannot be changed. Cancel it and create a new one."}
                    )
                for field in self.LOCKED_ONCE_ISSUED:
                    if field in attrs and attrs[field] != getattr(instance, field):
                        raise serializers.ValidationError({field: "This cannot be changed once the invoice is issued."})

        project = attrs.get("project", instance.project if instance else None)
        client = attrs.get("client", instance.client if instance else None)
        if project is not None and client is not None and project.client_id and project.client_id != client.pk:
            raise serializers.ValidationError({"project": "This system belongs to a different client."})
        return attrs

    def create(self, validated_data):
        items_data = validated_data.pop("items")
        issue = validated_data.pop("issue", False)
        user = self.context["request"].user
        with transaction.atomic():
            invoice = Invoice.objects.create(created_by=user, **validated_data)
            for item_data in items_data:
                InvoiceItem.objects.create(invoice=invoice, **item_data)
            if issue:
                invoice.issue()
        return invoice

    def update(self, instance, validated_data):
        validated_data.pop("issue", None)
        items_data = validated_data.pop("items", None)
        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            instance.save()
            if items_data is not None:
                instance.items.all().delete()
                for item_data in items_data:
                    InvoiceItem.objects.create(invoice=instance, **item_data)
            instance.refresh_status()
        return instance
