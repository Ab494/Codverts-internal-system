from rest_framework import serializers

from .models import Quotation, QuotationItem, SalesOrder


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
    client_name = serializers.CharField(source="client.name", read_only=True)

    class Meta:
        model = Quotation
        fields = [
            "id",
            "client",
            "client_name",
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