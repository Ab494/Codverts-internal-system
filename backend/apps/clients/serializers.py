from django.db import transaction
from rest_framework import serializers

from .models import Client, ClientActivity, ClientContact, ClientDocument


class ClientContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = ClientContact
        fields = [
            "id",
            "client",
            "first_name",
            "last_name",
            "job_title",
            "email",
            "phone",
            "is_primary",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class ClientDocumentSerializer(serializers.ModelSerializer):
    uploaded_by = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = ClientDocument
        fields = ["id", "client", "title", "file", "uploaded_by", "uploaded_at"]
        read_only_fields = ["id", "uploaded_by", "uploaded_at"]


class ClientActivitySerializer(serializers.ModelSerializer):
    logged_by = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = ClientActivity
        fields = [
            "id",
            "client",
            "activity_type",
            "summary",
            "details",
            "logged_by",
            "occurred_at",
            "created_at",
        ]
        read_only_fields = ["id", "logged_by", "created_at"]


class ClientListSerializer(serializers.ModelSerializer):
    account_manager_name = serializers.CharField(
        source="account_manager.full_name", read_only=True, default=""
    )

    class Meta:
        model = Client
        fields = [
            "id",
            "name",
            "slug",
            "status",
            "industry",
            "account_manager",
            "account_manager_name",
            "updated_at",
        ]


class PrimaryContactInputSerializer(serializers.Serializer):
    """The contact person saved together with a client."""

    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    job_title = serializers.CharField(max_length=100, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(max_length=30, required=False, allow_blank=True)


class ClientDetailSerializer(serializers.ModelSerializer):
    contacts = ClientContactSerializer(many=True, read_only=True)
    primary_contact = PrimaryContactInputSerializer(write_only=True, required=False)
    account_manager_name = serializers.CharField(
        source="account_manager.full_name", read_only=True, default=""
    )

    class Meta:
        model = Client
        fields = [
            "id",
            "name",
            "slug",
            "status",
            "industry",
            "website",
            "email",
            "phone",
            "address",
            "account_manager",
            "account_manager_name",
            "notes",
            "created_by",
            "contacts",
            "primary_contact",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "created_by", "created_at", "updated_at"]

    @transaction.atomic
    def create(self, validated_data):
        contact = validated_data.pop("primary_contact", None)
        client = super().create(validated_data)
        if contact:
            ClientContact.objects.create(client=client, is_primary=True, **contact)
        return client

    @transaction.atomic
    def update(self, instance, validated_data):
        contact = validated_data.pop("primary_contact", None)
        client = super().update(instance, validated_data)
        if contact:
            existing = client.contacts.filter(is_primary=True).first()
            if existing:
                for field, value in contact.items():
                    setattr(existing, field, value)
                existing.save()
            else:
                ClientContact.objects.create(client=client, is_primary=True, **contact)
        return client
