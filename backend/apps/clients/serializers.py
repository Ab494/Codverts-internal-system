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


class ClientDetailSerializer(serializers.ModelSerializer):
    contacts = ClientContactSerializer(many=True, read_only=True)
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
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "created_by", "created_at", "updated_at"]