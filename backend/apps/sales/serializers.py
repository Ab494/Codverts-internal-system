from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from apps.clients.models import Client

from .models import Lead, Opportunity, Quotation, QuotationItem, SalesOrder


class LeadSerializer(serializers.ModelSerializer):
    assigned_to_name = serializers.CharField(
        source="assigned_to.full_name", read_only=True, default=""
    )

    class Meta:
        model = Lead
        fields = [
            "id",
            "company_name",
            "contact_name",
            "email",
            "phone",
            "source",
            "status",
            "assigned_to",
            "assigned_to_name",
            "notes",
            "converted_client",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "converted_client", "created_by", "created_at", "updated_at"]


class LeadConvertSerializer(serializers.Serializer):
    opportunity_name = serializers.CharField(max_length=150)
    estimated_value = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True
    )
    industry = serializers.CharField(max_length=100, required=False, allow_blank=True)

    def save(self, **kwargs):
        lead = self.context["lead"]
        user = self.context["request"].user

        if lead.status == Lead.Status.CONVERTED:
            raise serializers.ValidationError("This lead has already been converted.")

        with transaction.atomic():
            client = Client.objects.create(
                name=lead.company_name,
                status=Client.Status.LEAD,
                industry=self.validated_data.get("industry", ""),
                email=lead.email,
                phone=lead.phone,
                account_manager=lead.assigned_to,
                created_by=user,
            )
            opportunity = Opportunity.objects.create(
                client=client,
                name=self.validated_data["opportunity_name"],
                estimated_value=self.validated_data.get("estimated_value"),
                salesperson=lead.assigned_to,
                created_by=user,
            )
            lead.status = Lead.Status.CONVERTED
            lead.converted_client = client
            lead.save(update_fields=["status", "converted_client", "updated_at"])

        return {"client": client, "opportunity": opportunity}


class OpportunitySerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.name", read_only=True)
    salesperson_name = serializers.CharField(
        source="salesperson.full_name", read_only=True, default=""
    )

    class Meta:
        model = Opportunity
        fields = [
            "id",
            "client",
            "client_name",
            "name",
            "stage",
            "estimated_value",
            "probability_percent",
            "expected_close_date",
            "salesperson",
            "salesperson_name",
            "lost_reason",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_by", "created_at", "updated_at"]


class QuotationItemSerializer(serializers.ModelSerializer):
    line_total = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = QuotationItem
        fields = ["id", "description", "quantity", "unit_price", "sort_order", "line_total"]
        read_only_fields = ["id"]


class QuotationSerializer(serializers.ModelSerializer):
    items = QuotationItemSerializer(many=True)
    subtotal = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    discount_amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    tax_amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    total = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    opportunity_name = serializers.CharField(source="opportunity.name", read_only=True)

    class Meta:
        model = Quotation
        fields = [
            "id",
            "opportunity",
            "opportunity_name",
            "reference",
            "status",
            "issue_date",
            "valid_until",
            "tax_percent",
            "discount_percent",
            "notes",
            "items",
            "subtotal",
            "discount_amount",
            "tax_amount",
            "total",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "reference", "created_by", "created_at", "updated_at"]

    def create(self, validated_data):
        items_data = validated_data.pop("items")
        user = self.context["request"].user
        quotation = Quotation.objects.create(created_by=user, **validated_data)
        for item_data in items_data:
            QuotationItem.objects.create(quotation=quotation, **item_data)
        return quotation

    def update(self, instance, validated_data):
        items_data = validated_data.pop("items", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if items_data is not None:
            instance.items.all().delete()
            for item_data in items_data:
                QuotationItem.objects.create(quotation=instance, **item_data)

        return instance


class SalesOrderSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.name", read_only=True)
    quotation_reference = serializers.CharField(source="quotation.reference", read_only=True)

    class Meta:
        model = SalesOrder
        fields = [
            "id",
            "quotation",
            "quotation_reference",
            "client",
            "client_name",
            "reference",
            "status",
            "order_date",
            "salesperson",
            "account_manager",
            "total_value",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "reference", "total_value", "created_by", "created_at", "updated_at"]

    def create(self, validated_data):
        user = self.context["request"].user
        return SalesOrder.objects.create(created_by=user, **validated_data)