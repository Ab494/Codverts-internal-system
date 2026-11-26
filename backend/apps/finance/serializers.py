from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from apps.accounts.permissions import has_code

from .models import Invoice, InvoiceItem, Payment, RenewalPlan
from .services import add_year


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
    renewal_plan = serializers.SerializerMethodField()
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
            "plan",
            "renewal_plan",
            "period_start",
            "period_end",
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
        read_only_fields = [
            "id",
            "reference",
            "status",
            "plan",
            "period_start",
            "period_end",
            "created_by",
            "created_at",
            "updated_at",
        ]

    def get_renewal_plan(self, obj):
        plan = getattr(obj, "started_plan", None)
        return plan.pk if plan else None

    LOCKED_ONCE_ISSUED = ("client", "tax_percent", "discount_percent", "issue_date", "invoice_type")

    def validate(self, attrs):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        instance = self.instance

        if attrs.get("issue"):
            if instance is not None:
                raise serializers.ValidationError({"issue": "Use the issue action on an existing invoice."})
            if not (user and has_code(user, "finance.approve_invoice")):
                raise serializers.ValidationError({"issue": "Your role cannot approve invoices, so this is saved as a draft."})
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


class RenewalPlanSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.name", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True, default="")
    source_invoice_reference = serializers.CharField(source="source_invoice.reference", read_only=True, default="")
    renewal_invoices = serializers.SerializerMethodField()

    class Meta:
        model = RenewalPlan
        fields = [
            "id",
            "client",
            "client_name",
            "project",
            "project_name",
            "source_invoice",
            "source_invoice_reference",
            "name",
            "annual_amount",
            "increase_percent",
            "tax_percent",
            "covered_modules",
            "next_renewal_date",
            "notice_days",
            "status",
            "renewal_invoices",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_by", "created_at", "updated_at"]
        extra_kwargs = {
            "client": {"required": False},
            "name": {"required": False},
            "next_renewal_date": {"required": False},
        }

    def get_renewal_invoices(self, obj):
        rows = sorted(obj.invoices.all(), key=lambda i: (i.period_start or i.issue_date), reverse=True)
        return [
            {
                "id": i.id,
                "reference": i.reference,
                "status": i.status,
                "period_start": i.period_start.isoformat() if i.period_start else None,
                "period_end": i.period_end.isoformat() if i.period_end else None,
                "total": str(i.total),
            }
            for i in rows
        ]

    def validate(self, attrs):
        inst = self.instance
        if inst is not None:
            for locked in ("client", "source_invoice"):
                if locked in attrs and attrs[locked] != getattr(inst, locked):
                    raise serializers.ValidationError({locked: "This cannot be changed after the plan is created."})
        else:
            source = attrs.get("source_invoice")
            if source is not None:
                if source.status == Invoice.Status.DRAFT:
                    raise serializers.ValidationError({"source_invoice": "Issue the invoice before setting up a renewal."})
                if source.status == Invoice.Status.CANCELLED:
                    raise serializers.ValidationError({"source_invoice": "This invoice is cancelled."})
                if hasattr(source, "started_plan"):
                    raise serializers.ValidationError({"source_invoice": "This invoice already has a renewal plan."})
                if attrs.get("client") not in (None, source.client):
                    raise serializers.ValidationError({"client": "This is not the invoice's client."})
                attrs["client"] = source.client
                attrs.setdefault("project", source.project)
                attrs.setdefault("tax_percent", source.tax_percent)
                if not attrs.get("next_renewal_date"):
                    attrs["next_renewal_date"] = add_year(source.period_start or source.issue_date)
                if "covered_modules" not in attrs:
                    names = [m for m in source.items.values_list("module", flat=True) if m]
                    attrs["covered_modules"] = ", ".join(dict.fromkeys(names))
            else:
                if not attrs.get("client"):
                    raise serializers.ValidationError({"client": "Choose a client or an invoice to start from."})
                if not attrs.get("next_renewal_date"):
                    raise serializers.ValidationError({"next_renewal_date": "Enter the next renewal date."})

        client = attrs.get("client", inst.client if inst else None)
        project = attrs.get("project", inst.project if inst else None)
        if project is not None and client is not None and project.client_id and project.client_id != client.pk:
            raise serializers.ValidationError({"project": "This system belongs to a different client."})
        if not (attrs.get("name") or (inst and inst.name)):
            base = project.name if project is not None else client.name
            attrs["name"] = f"{base} annual renewal"
        return attrs
