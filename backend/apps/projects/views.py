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


class ProjectViewSet(viewsets.ModelViewSet):
    queryset = Project.objects.select_related(
        "client", "sales_order", "project_manager", "system"
    ).prefetch_related("project_members__user", "technologies", "modules", "deployments")
    permission_classes = [ModuleRolePermission]
    module = "projects"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "priority", "client", "project_manager", "system", "kind"]
    search_fields = ["name", "client__name"]
    ordering_fields = ["created_at", "deadline", "updated_at"]
    ordering = ["-created_at"]

    def get_serializer_class(self):
        if self.action == "list":
            return ProjectListSerializer
        return ProjectDetailSerializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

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