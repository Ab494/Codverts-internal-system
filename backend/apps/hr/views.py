from django.http import Http404
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from apps.accounts.permissions import ModuleRolePermission
from apps.organization.models import Department, EmployeeProfile
from apps.organization.serializers import TeamMemberSerializer

from .employment_preview import (
    CanPreviewEmployment,
    EmploymentOptionsSerializer,
    OptionsDateSerializer,
    employment_options,
    EmploymentPreviewSerializer,
    EmploymentProposalSerializer,
    preview_employment,
)
from .models import Position, SECRET_FIELDS, SensitiveAccessLog
from .serializers import (
    DirectoryOptionsSerializer,
    EmploymentHistorySerializer,
    HireEmployeeSerializer,
    HireOptionsSerializer,
    MaskedPrivateDetailsSerializer,
    PeopleProfileSerializer,
    RevealedIdentifierSerializer,
    RevealIdentifierSerializer,
    supervisor_accounts,
    unassigned_accounts,
)


class PeopleEmployeeViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = EmployeeProfile.objects.select_related(
        "user", "department", "supervisor"
    ).prefetch_related("skills")
    serializer_class = TeamMemberSerializer
    permission_classes = [ModuleRolePermission]
    module = "people"
    action_codes = {
        "list": "people.view_records",
        "directory_options": "people.view_records",
        "retrieve": "people.view_records",
        "employment_history": "people.view_records",
        "private_details": "people.view_records",
        "reveal": "people.view_sensitive_ids",
        "hire": "people.hire",
    }
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["department", "employment_type", "employment_status"]
    search_fields = ["employee_id", "user__first_name", "user__last_name", "user__email", "job_title"]
    ordering_fields = ["employee_id", "job_title", "date_hired"]
    ordering = ["employee_id"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action in ("private_details", "reveal"):
            return queryset.select_related("private")
        return queryset

    def get_serializer_class(self):
        if self.action == "hire":
            return HireEmployeeSerializer if self.request.method == "POST" else HireOptionsSerializer
        return {
            "retrieve": PeopleProfileSerializer,
            "employment_history": EmploymentHistorySerializer,
            "private_details": MaskedPrivateDetailsSerializer,
            "reveal": RevealIdentifierSerializer,
        }.get(self.action, super().get_serializer_class())

    @action(detail=False, url_path="directory-options", filter_backends=[],
            pagination_class=None, serializer_class=DirectoryOptionsSerializer)
    def directory_options(self, request):
        department_ids = self.get_queryset().order_by().values("department_id")
        return Response(self.get_serializer({
            "departments": Department.objects.filter(pk__in=department_ids).order_by("name"),
            "statuses": dict(EmployeeProfile.EmploymentStatus.choices),
        }).data)

    @extend_schema(parameters=[OptionsDateSerializer], responses={200: EmploymentOptionsSerializer})
    @action(detail=True, url_path="employment-options", filter_backends=[], pagination_class=None,
            permission_classes=[CanPreviewEmployment], serializer_class=EmploymentOptionsSerializer)
    def employment_options(self, request, pk=None):
        employee = self.get_object()
        params = OptionsDateSerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        day = params.validated_data.get("effective_from", timezone.localdate())
        options = employment_options(employee, day, self.get_queryset())
        return Response(self.get_serializer(options).data, headers={"Cache-Control": "no-store"})

    @extend_schema(request=EmploymentProposalSerializer, responses={200: EmploymentPreviewSerializer})
    @action(
        detail=True, methods=["post"], url_path="employment-preview", filter_backends=[],
        permission_classes=[CanPreviewEmployment], parser_classes=[JSONParser],
        serializer_class=EmploymentProposalSerializer, pagination_class=None,
    )
    def employment_preview(self, request, pk=None):
        employee = self.get_object()
        proposal = self.get_serializer(data=request.data)
        proposal.is_valid(raise_exception=True)
        result = preview_employment(employee, proposal.validated_data)
        return Response(EmploymentPreviewSerializer(result).data, headers={"Cache-Control": "no-store"})

    @extend_schema(responses=EmploymentHistorySerializer(many=True))
    @action(detail=True, url_path="employment-history", filter_backends=[])
    def employment_history(self, request, pk=None):
        records = self.get_object().employment_records.select_related("department", "position", "supervisor")
        page = self.paginate_queryset(records)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(records, many=True).data)

    @action(detail=True, url_path="private-details", filter_backends=[])
    def private_details(self, request, pk=None):
        private = getattr(self.get_object(), "private", None)
        masked = {field: private.masked(field) if private else "" for field in SECRET_FIELDS}
        return Response(self.get_serializer(masked).data)

    @extend_schema(responses=RevealedIdentifierSerializer)
    @action(detail=True, methods=["post"], url_path="private-details/reveal", filter_backends=[])
    def reveal(self, request, pk=None):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        field = serializer.validated_data["field"]
        profile = self.get_object()
        private = getattr(profile, "private", None)
        value = private.get_secret(field) if private else ""
        if not value:
            raise Http404("This identifier is not on file.")

        SensitiveAccessLog.objects.create(
            user=request.user,
            employee=profile,
            kind=field,
            ip_address=request.META.get("REMOTE_ADDR") or None,
        )
        return Response({"field": field, "value": value}, headers={"Cache-Control": "no-store"})

    @extend_schema(methods=["GET"], responses=HireOptionsSerializer)
    @extend_schema(methods=["POST"], request=HireEmployeeSerializer, responses={201: PeopleProfileSerializer})
    @action(detail=False, methods=["get", "post"], filter_backends=[], pagination_class=None)
    @sensitive_variables()
    def hire(self, request):
        if request.method != "POST":
            options = {
                "accounts": unassigned_accounts(),
                "supervisors": supervisor_accounts(),
                "departments": Department.objects.all(),
                "positions": Position.objects.filter(is_active=True),
            }
            return Response(self.get_serializer(options).data)

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = serializer.save()
        return Response(PeopleProfileSerializer(profile).data, status=status.HTTP_201_CREATED)
