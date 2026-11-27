from django.contrib.auth import get_user_model
from django.db.models import Count
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import ModuleRolePermission

from .access import is_hr_or_admin
from .models import Assessment, Department, EmployeeProfile, Skill
from .serializers import (
    AssessmentSerializer,
    DepartmentSerializer,
    EmployeeProfileSerializer,
    SkillSerializer,
    TeamMemberDetailSerializer,
    TeamMemberSerializer,
)

User = get_user_model()


class DepartmentViewSet(viewsets.ModelViewSet):
    queryset = Department.objects.select_related("head").annotate(
        employee_count=Count("employees")
    )
    serializer_class = DepartmentSerializer
    permission_classes = [ModuleRolePermission]
    module = "organization"
    action_codes = {
        "list": "organization.access_departments",
        "retrieve": "organization.access_departments",
        "create": "organization.add_departments",
        "update": "organization.edit_departments",
        "partial_update": "organization.edit_departments",
        "destroy": "organization.edit_departments",
    }
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name"]
    ordering = ["name"]


class SkillViewSet(viewsets.ModelViewSet):
    queryset = Skill.objects.all()
    serializer_class = SkillSerializer
    permission_classes = [ModuleRolePermission]
    module = "team"
    action_codes = {
        "create": "organization.manage_skills",
        "update": "organization.manage_skills",
        "partial_update": "organization.manage_skills",
        "destroy": "organization.manage_skills",
    }
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name"]
    ordering = ["name"]


class EmployeeProfileViewSet(viewsets.ModelViewSet):
    """HR management of profiles. No DELETE: set the status to terminated."""

    queryset = EmployeeProfile.objects.select_related(
        "user", "department", "supervisor", "private"
    ).prefetch_related("skills")
    serializer_class = EmployeeProfileSerializer
    permission_classes = [ModuleRolePermission]
    module = "organization"
    action_codes = {
        "create": "team.edit_profiles",
        "update": "team.edit_profiles",
        "partial_update": "team.edit_profiles",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["department", "employment_type", "employment_status"]
    search_fields = ["employee_id", "user__email", "user__first_name", "user__last_name"]
    ordering = ["employee_id"]

    @action(detail=False, methods=["get"], url_path="unassigned-users")
    def unassigned_users(self, request):
        """Active users without a profile yet, for the HR create form."""
        users = User.objects.filter(employee_profile__isnull=True, is_active=True)
        return Response(
            [{"id": u.id, "full_name": u.full_name, "email": u.email} for u in users]
        )


class TeamViewSet(viewsets.ReadOnlyModelViewSet):
    """Staff directory. Safe fields only, readable by every signed-in role."""

    permission_classes = [ModuleRolePermission]
    module = "team"
    action_codes = {
        "list": "team.access",
        "retrieve": "team.view_profiles",
    }
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["department", "employment_type", "employment_status"]
    search_fields = [
        "user__first_name",
        "user__last_name",
        "user__email",
        "job_title",
        "specialization",
        "skills__name",
    ]
    ordering = ["user__first_name", "user__last_name"]

    def get_queryset(self):
        qs = EmployeeProfile.objects.select_related(
            "user", "department", "supervisor"
        ).prefetch_related("skills")
        if self.action == "list":
            qs = qs.exclude(employment_status=EmployeeProfile.EmploymentStatus.TERMINATED)
        return qs

    def get_serializer_class(self):
        if self.action == "retrieve":
            return TeamMemberDetailSerializer
        return TeamMemberSerializer


class AssessmentViewSet(viewsets.ModelViewSet):
    """
    HR and admins see every assessment. A supervisor sees and writes only
    those of their own reports. Assessments are records, so no DELETE.
    """

    serializer_class = AssessmentSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["employee", "assessment_type"]
    ordering = ["-assessed_on", "-id"]

    def get_queryset(self):
        qs = Assessment.objects.select_related("employee__user", "assessed_by")
        user = self.request.user
        if is_hr_or_admin(user):
            return qs
        return qs.filter(employee__supervisor=user)

    def perform_create(self, serializer):
        serializer.save(assessed_by=self.request.user)

