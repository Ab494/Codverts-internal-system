from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from apps.accounts.permissions import ModuleRolePermission
from rest_framework.response import Response

from .models import Project, ProjectActivity, ProjectDocument, ProjectMember
from .serializers import (
    ProjectActivitySerializer,
    ProjectCreateFromSalesOrderSerializer,
    ProjectDetailSerializer,
    ProjectDocumentSerializer,
    ProjectListSerializer,
    ProjectMemberSerializer,
)


from apps.accounts.permissions import can_read_module as _can_read_module
from .technical import TechnicalOrReceiverPermission, received_project_ids


class ProjectViewSet(viewsets.ModelViewSet):
    queryset = Project.objects.select_related(
        "client", "sales_order", "project_manager", "system"
    ).prefetch_related("project_members__user", "technologies", "modules", "deployments")
    permission_classes = [TechnicalOrReceiverPermission]
    module = "projects"
    action_codes = {
        "create": "systems.add_system",
        "destroy": "systems.delete_system",
        "update": ("systems.edit_details", "systems.edit_requirements"),
        "partial_update": ("systems.edit_details", "systems.edit_requirements"),
    }
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "priority", "client", "project_manager", "system", "kind"]
    search_fields = ["name", "client__name"]
    ordering_fields = ["created_at", "deadline", "updated_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        qs = super().get_queryset()
        if _can_read_module(self.request.user, "projects"):
            return qs
        return qs.filter(id__in=received_project_ids(self.request.user))

    def get_serializer_class(self):
        if self.action == "list":
            return ProjectListSerializer
        return ProjectDetailSerializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    @action(detail=False, methods=["get"])
    def summary(self, request):
        from django.db.models import Count, Q
        from rest_framework.exceptions import PermissionDenied

        if not _can_read_module(request.user, "projects"):
            raise PermissionDenied("Your role does not have access to this action.")
        from django.utils import timezone
        from rest_framework.response import Response

        open_states = [Project.Status.PLANNING, Project.Status.ACTIVE, Project.Status.ON_HOLD]
        agg = Project.objects.aggregate(
            total=Count("id"),
            planning=Count("id", filter=Q(status=Project.Status.PLANNING)),
            active=Count("id", filter=Q(status=Project.Status.ACTIVE)),
            on_hold=Count("id", filter=Q(status=Project.Status.ON_HOLD)),
            completed=Count("id", filter=Q(status=Project.Status.COMPLETED)),
            cancelled=Count("id", filter=Q(status=Project.Status.CANCELLED)),
            custom=Count("id", filter=Q(kind="custom")),
            saas=Count("id", filter=Q(kind="saas")),
            overdue=Count(
                "id", filter=Q(status__in=open_states, deadline__lt=timezone.localdate())
            ),
        )
        return Response(agg)

    @action(detail=False, methods=["post"], url_path="from-sales-order")
    def from_sales_order(self, request):
        serializer = ProjectCreateFromSalesOrderSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        project = serializer.save()
        return Response(
            ProjectDetailSerializer(project).data, status=status.HTTP_201_CREATED
        )


class ProjectMemberViewSet(viewsets.ModelViewSet):
    queryset = ProjectMember.objects.select_related("project", "user")
    serializer_class = ProjectMemberSerializer
    permission_classes = [ModuleRolePermission]
    module = "projects"
    action_codes = {
        "create": "systems.assign_team",
        "update": "systems.assign_team",
        "partial_update": "systems.assign_team",
        "destroy": "systems.assign_team",
    }
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["project", "user"]


class ProjectDocumentViewSet(viewsets.ModelViewSet):
    queryset = ProjectDocument.objects.select_related("project", "uploaded_by")
    serializer_class = ProjectDocumentSerializer
    permission_classes = [ModuleRolePermission]
    module = "projects"
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["project"]

    def perform_create(self, serializer):
        serializer.save(uploaded_by=self.request.user)


class ProjectActivityViewSet(viewsets.ModelViewSet):
    queryset = ProjectActivity.objects.select_related("project", "logged_by")
    serializer_class = ProjectActivitySerializer
    permission_classes = [ModuleRolePermission]
    module = "projects"
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["project", "activity_type"]
    ordering = ["-occurred_at"]

    def perform_create(self, serializer):
        serializer.save(logged_by=self.request.user)