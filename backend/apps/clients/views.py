from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from apps.accounts.permissions import ModuleRolePermission

from .models import Client, ClientActivity, ClientContact, ClientDocument
from .pagination import ClientPagination
from .serializers import (
    ClientActivitySerializer,
    ClientContactSerializer,
    ClientDetailSerializer,
    ClientDocumentSerializer,
    ClientListSerializer,
)


class ClientViewSet(viewsets.ModelViewSet):
    queryset = Client.objects.select_related("account_manager").prefetch_related("contacts")
    permission_classes = [ModuleRolePermission]
    module = "clients"
    action_codes = {
        "create": "clients.add_client",
        "update": "clients.edit_client",
        "partial_update": "clients.edit_client",
        "destroy": "clients.delete_client",
    }
    pagination_class = ClientPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "industry", "account_manager"]
    search_fields = ["name", "email", "phone"]
    ordering_fields = ["name", "status", "industry", "updated_at", "created_at"]
    ordering = ["name"]

    def get_serializer_class(self):
        if self.action == "list":
            return ClientListSerializer
        return ClientDetailSerializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class ClientContactViewSet(viewsets.ModelViewSet):
    queryset = ClientContact.objects.select_related("client")
    serializer_class = ClientContactSerializer
    permission_classes = [ModuleRolePermission]
    module = "clients"
    action_codes = {
        "create": "clients.add_contacts",
        "update": "clients.edit_contacts",
        "partial_update": "clients.edit_contacts",
        "destroy": "clients.edit_contacts",
    }
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["client", "is_primary"]


class ClientDocumentViewSet(viewsets.ModelViewSet):
    queryset = ClientDocument.objects.select_related("client", "uploaded_by")
    serializer_class = ClientDocumentSerializer
    permission_classes = [ModuleRolePermission]
    module = "clients"
    action_codes = {
        "create": "clients.edit_client",
        "update": "clients.edit_client",
        "partial_update": "clients.edit_client",
        "destroy": "clients.edit_client",
    }
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["client"]

    def perform_create(self, serializer):
        serializer.save(uploaded_by=self.request.user)


class ClientActivityViewSet(viewsets.ModelViewSet):
    queryset = ClientActivity.objects.select_related("client", "logged_by")
    serializer_class = ClientActivitySerializer
    permission_classes = [ModuleRolePermission]
    module = "clients"
    action_codes = {
        "create": "clients.add_notes",
        "update": "clients.add_notes",
        "partial_update": "clients.add_notes",
        "destroy": "clients.add_notes",
    }
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["client", "activity_type"]
    ordering = ["-occurred_at"]

    def perform_create(self, serializer):
        serializer.save(logged_by=self.request.user)