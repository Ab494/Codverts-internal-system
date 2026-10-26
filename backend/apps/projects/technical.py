import re

from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, serializers, viewsets

from apps.accounts.permissions import ModuleRolePermission

from .models import ProjectTechnicalRecord

SECRET_PATTERN = re.compile(r"(password|passwd|pwd|secret|token)\s*[:=]", re.IGNORECASE)


class ProjectTechnicalRecordSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    credentials_holder_name = serializers.SerializerMethodField()

    class Meta:
        model = ProjectTechnicalRecord
        fields = [
            "id", "project", "project_name", "domain_name", "application_url", "staging_url",
            "hosting_provider", "hosting_panel", "server_name", "server_ip",
            "technology_stack", "database", "deployment_method", "documentation",
            "documentation_url", "credentials_reference", "credentials_holder",
            "credentials_holder_name", "updated_by", "created_at", "updated_at",
        ]
        read_only_fields = ["updated_by", "created_at", "updated_at"]

    def get_credentials_holder_name(self, obj):
        return obj.credentials_holder.full_name if obj.credentials_holder else ""

    def validate_credentials_reference(self, value):
        if SECRET_PATTERN.search(value):
            raise serializers.ValidationError(
                "Store only where the credentials are kept, never the credentials themselves."
            )
        return value


class ProjectTechnicalRecordViewSet(viewsets.ModelViewSet):
    queryset = ProjectTechnicalRecord.objects.select_related(
        "project", "credentials_holder", "updated_by"
    )
    serializer_class = ProjectTechnicalRecordSerializer
    permission_classes = [ModuleRolePermission]
    module = "technical"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ["project", "hosting_provider", "deployment_method"]
    search_fields = ["project__name", "domain_name", "server_name", "server_ip"]

    def perform_create(self, serializer):
        serializer.save(updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)
