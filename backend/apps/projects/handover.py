from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, serializers, viewsets

from apps.accounts.permissions import ModuleRolePermission

from .models import ProjectAccess, ProjectHandover
from .technical import SECRET_PATTERN

NO_SECRETS = "Never store passwords or tokens here. Keep them in your password manager and note where."


def _reject_secrets(value):
    if SECRET_PATTERN.search(value or ""):
        raise serializers.ValidationError(NO_SECRETS)
    return value


class ProjectAccessSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = ProjectAccess
        fields = [
            "id", "project", "project_name", "access_type", "label", "url", "username",
            "credentials_reference", "received_from", "received_on", "received_via",
            "verified_on", "notes", "updated_by", "created_at", "updated_at",
        ]
        read_only_fields = ["updated_by", "created_at", "updated_at"]

    def validate_credentials_reference(self, value):
        return _reject_secrets(value)

    def validate_notes(self, value):
        return _reject_secrets(value)


class ProjectHandoverSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    received_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ProjectHandover
        fields = [
            "id", "project", "project_name", "handed_over_by", "received_by", "received_by_name",
            "handover_date", "status", "access_received", "source_code_received",
            "database_received", "documentation_received", "verified_working", "notes",
            "updated_by", "created_at", "updated_at",
        ]
        read_only_fields = ["updated_by", "created_at", "updated_at"]

    def get_received_by_name(self, obj):
        return obj.received_by.full_name if obj.received_by else ""

    def validate_notes(self, value):
        return _reject_secrets(value)


class _TechnicalBase(viewsets.ModelViewSet):
    permission_classes = [ModuleRolePermission]
    module = "technical"

    def perform_create(self, serializer):
        serializer.save(updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class ProjectAccessViewSet(_TechnicalBase):
    queryset = ProjectAccess.objects.select_related("project")
    serializer_class = ProjectAccessSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ["project", "access_type"]
    search_fields = ["label", "url", "username", "project__name"]


class ProjectHandoverViewSet(_TechnicalBase):
    queryset = ProjectHandover.objects.select_related("project", "received_by")
    serializer_class = ProjectHandoverSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["project", "status"]
