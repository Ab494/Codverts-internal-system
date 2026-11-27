from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import filters, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.accounts.permissions import has_code
from apps.organization.models import Department

from .models import Applicant, Vacancy


class CanManageRecruitment(BasePermission):
    def has_permission(self, request, view):
        return has_code(request.user, "people.manage_recruitment")


class VacancySerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True, default="")
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Vacancy
        fields = [
            "id", "title", "department", "department_name", "description",
            "closes_on", "status", "status_label", "created_at",
        ]


class ApplicantSerializer(serializers.ModelSerializer):
    vacancy_title = serializers.CharField(source="vacancy.title", read_only=True)
    stage_label = serializers.CharField(source="get_stage_display", read_only=True)

    class Meta:
        model = Applicant
        fields = ["id", "name", "email", "vacancy", "vacancy_title", "stage", "stage_label", "notes", "created_at"]


class VacancyOptionSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Vacancy
        fields = ["id", "title", "status_label"]


class DepartmentOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name"]


@method_decorator(never_cache, name="dispatch")
class RecruitmentViewSet(viewsets.ModelViewSet):
    permission_classes = [CanManageRecruitment]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]


class VacancyViewSet(RecruitmentViewSet):
    queryset = Vacancy.objects.select_related("department")
    serializer_class = VacancySerializer
    filterset_fields = ["status"]
    search_fields = ["title", "department__name"]

    @extend_schema(responses=VacancyOptionSerializer(many=True))
    @action(detail=False, url_path="options", filter_backends=[], pagination_class=None)
    def choices(self, request):
        return Response(VacancyOptionSerializer(Vacancy.objects.order_by("title", "pk"), many=True).data)

    @extend_schema(responses=DepartmentOptionSerializer(many=True))
    @action(detail=False, filter_backends=[], pagination_class=None)
    def departments(self, request):
        return Response(DepartmentOptionSerializer(Department.objects.all(), many=True).data)


class ApplicantViewSet(RecruitmentViewSet):
    queryset = Applicant.objects.select_related("vacancy")
    serializer_class = ApplicantSerializer
    filterset_fields = ["stage", "vacancy"]
    search_fields = ["name", "vacancy__title"]
