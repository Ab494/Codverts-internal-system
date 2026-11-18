from django.db.models import Count
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets

from apps.accounts.permissions import ModuleRolePermission

from .models import Deployment, Module, System
from .serializers import DeploymentSerializer, ModuleSerializer, SystemSerializer


class SystemViewSet(viewsets.ModelViewSet):
    serializer_class = SystemSerializer
    permission_classes = [ModuleRolePermission]
    module = "systems"
    http_method_names = ["get", "post", "patch", "head", "options"]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["kind", "status", "owner"]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "status", "created_at"]
    ordering = ["name"]

    def get_queryset(self):
        return System.objects.select_related("owner").annotate(
            module_count=Count("modules", distinct=True),
            deployment_count=Count("deployments", distinct=True),
        )


class ModuleViewSet(viewsets.ModelViewSet):
    serializer_class = ModuleSerializer
    permission_classes = [ModuleRolePermission]
    module = "systems"
    action_codes = {
        "create": "systems.add_modules",
        "update": "systems.edit_modules",
        "partial_update": "systems.edit_modules",
        "destroy": "systems.edit_modules",
    }
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["project", "system", "status", "owner"]
    search_fields = ["name", "description", "system__name"]
    ordering_fields = ["name", "status", "created_at"]
    ordering = ["project__name", "name"]
    queryset = Module.objects.select_related("project", "system", "owner")


class DeploymentViewSet(viewsets.ModelViewSet):
    serializer_class = DeploymentSerializer
    permission_classes = [ModuleRolePermission]
    module = "systems"
    action_codes = {
        "create": "systems.add_deployments",
        "update": "systems.edit_deployments",
        "partial_update": "systems.edit_deployments",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["project", "system", "client", "status"]
    search_fields = ["system__name", "client__name", "environment_url", "host"]
    ordering_fields = ["started_on", "created_at", "status"]
    ordering = ["project__name", "client__name"]
    queryset = Deployment.objects.select_related("project", "system", "client")
