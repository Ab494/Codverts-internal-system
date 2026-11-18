import re

from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, serializers, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS

from apps.accounts.permissions import ModuleRolePermission, can_read_module

from .models import ProjectHandover, ProjectTechnicalRecord

SECRET_PATTERN = re.compile(r"(password|passwd|pwd|secret|token)\s*[:=]", re.IGNORECASE)

# The technical fields that can be ticked for hand-over, one by one.
TECH_FIELDS = (
    "domain_name", "application_url", "staging_url", "hosting_provider", "hosting_panel",
    "server_name", "server_ip", "technology_stack", "database", "deployment_method",
    "documentation", "documentation_url", "credentials_reference",
)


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
            "credentials_holder_name", "handed_over_fields", "updated_by", "created_at", "updated_at",
        ]
        read_only_fields = ["updated_by", "created_at", "updated_at"]

    def get_credentials_holder_name(self, obj):
        return obj.credentials_holder.full_name if obj.credentials_holder else ""

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and not can_read_module(user, "technical"):
            shared = set(instance.handed_over_fields or [])
            for name in TECH_FIELDS:
                if name not in shared:
                    data[name] = None if name == "server_ip" else ""
            data["credentials_holder"] = None
            data["credentials_holder_name"] = ""
        return data

    def validate_credentials_reference(self, value):
        if SECRET_PATTERN.search(value):
            raise serializers.ValidationError(
                "Store only where the credentials are kept, never the credentials themselves."
            )
        return value


SENT_STATES = (ProjectHandover.Status.HANDED_OVER, ProjectHandover.Status.ACCEPTED)


def received_project_ids(user):
    """Systems whose handover was sent to this user."""
    return ProjectHandover.objects.filter(received_by=user, status__in=SENT_STATES).values_list(
        "project_id", flat=True
    )


def is_receiver(user, project_id):
    return received_project_ids(user).filter(project_id=project_id).exists()


def deny_if_pending_receiver(user, project_id):
    """Someone receiving a waiting handover is read-only on that system until they accept."""
    waiting = ProjectHandover.objects.filter(
        project_id=project_id, received_by=user, status=ProjectHandover.Status.HANDED_OVER
    ).exclude(from_user=user)
    if waiting.exists():
        raise PermissionDenied("You are receiving this system. It is read-only until you accept the handover.")


class TechnicalOrReceiverPermission(ModuleRolePermission):
    """Role rules as usual, plus read-only access for people receiving a sent handover."""

    def has_permission(self, request, view):
        if super().has_permission(request, view):
            return True
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method not in SAFE_METHODS:
            return False
        return received_project_ids(user).exists()


class ProjectTechnicalRecordViewSet(viewsets.ModelViewSet):
    queryset = ProjectTechnicalRecord.objects.select_related(
        "project", "credentials_holder", "updated_by"
    )
    serializer_class = ProjectTechnicalRecordSerializer
    permission_classes = [TechnicalOrReceiverPermission]
    module = "technical"
    action_codes = {
        "create": "technical.edit_record",
        "update": "technical.edit_record",
        "partial_update": "technical.edit_record",
        "destroy": "technical.edit_record",
    }
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ["project", "hosting_provider", "deployment_method"]
    search_fields = ["project__name", "domain_name", "server_name", "server_ip"]

    def get_queryset(self):
        qs = super().get_queryset()
        if can_read_module(self.request.user, "technical"):
            return qs
        return qs.filter(project_id__in=received_project_ids(self.request.user))

    def perform_create(self, serializer):
        deny_if_pending_receiver(self.request.user, serializer.validated_data["project"].id)
        serializer.save(updated_by=self.request.user)

    def perform_update(self, serializer):
        deny_if_pending_receiver(self.request.user, serializer.instance.project_id)
        serializer.save(updated_by=self.request.user)

    def perform_destroy(self, instance):
        deny_if_pending_receiver(self.request.user, instance.project_id)
        super().perform_destroy(instance)
