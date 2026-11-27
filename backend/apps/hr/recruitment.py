from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import filters, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.accounts.permissions import has_code
from apps.organization.models import Department

from .models import Applicant, ApplicantAttachment, Vacancy
from .recruitment_email import import_application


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


class ApplicantAttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicantAttachment
        fields = ["id", "original_name"]


class ApplicantSerializer(serializers.ModelSerializer):
    vacancy = serializers.PrimaryKeyRelatedField(queryset=Vacancy.objects.all())
    vacancy_title = serializers.CharField(source="vacancy.title", read_only=True, default="")
    stage_label = serializers.CharField(source="get_stage_display", read_only=True)
    attachments = ApplicantAttachmentSerializer(many=True, read_only=True)
    source = serializers.SerializerMethodField()

    class Meta:
        model = Applicant
        fields = [
            "id", "name", "email", "vacancy", "vacancy_title", "stage", "stage_label", "notes",
            "created_at", "source", "email_subject", "email_message", "attachments",
        ]
        read_only_fields = ["email_subject", "email_message"]

    def get_source(self, item) -> str:
        return "email" if item.email_import_key else "manual"


class ApplicationEmailSerializer(serializers.Serializer):
    file = serializers.FileField()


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
    queryset = Applicant.objects.select_related("vacancy").prefetch_related("attachments")
    serializer_class = ApplicantSerializer
    filterset_fields = {"stage": ["exact"], "vacancy": ["exact", "isnull"]}
    search_fields = ["name", "vacancy__title"]

    @extend_schema(request=ApplicationEmailSerializer, responses={200: ApplicantSerializer, 201: ApplicantSerializer})
    @action(detail=False, methods=["post"], url_path="import-email", parser_classes=[MultiPartParser])
    def import_email(self, request):
        serializer = ApplicationEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        applicant, created = import_application(serializer.validated_data["file"])
        return Response(
            ApplicantSerializer(applicant).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @extend_schema(responses=OpenApiTypes.BINARY)
    @action(detail=True, url_path=r"attachments/(?P<attachment_id>[0-9]+)/download", filter_backends=[])
    def download_attachment(self, request, pk=None, attachment_id=None):
        item = get_object_or_404(self.get_object().attachments, pk=attachment_id)
        try:
            stream = item.file.open("rb")
        except FileNotFoundError:
            raise Http404("This attachment is unavailable.") from None
        response = FileResponse(
            stream, as_attachment=True, filename=item.original_name, content_type="application/octet-stream",
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
