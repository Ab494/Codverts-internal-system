import re

from django.conf import settings
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import filters, generics, mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import has_code
from apps.organization.models import EmployeeProfile

from .models import EmployeeDocument, SensitiveAccessLog


def permitted_categories(user, *, write=False):
    access = [
        (("contract",), "people.manage_contracts", "people.view_contracts"),
        (("letter", "certificate", "other"), "people.manage_documents", "people.view_documents"),
    ]
    return [
        category
        for categories, manage, view in access
        if has_code(user, manage) or (not write and has_code(user, view))
        for category in categories
    ]


class EmployeeDocumentPermission(BasePermission):
    def has_permission(self, request, view):
        write = view.action in ("create", "partial_update", "employees")
        return bool(permitted_categories(request.user, write=write))


class EmployeeDocumentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    category_label = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = EmployeeDocument
        fields = [
            "id", "employee", "employee_name", "employee_code", "title", "category", "category_label",
            "original_name", "expires_on", "visible_to_employee", "created_at",
        ]
        read_only_fields = ["id", "employee", "category", "original_name", "created_at"]


class EmployeeDocumentUploadSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmployeeDocument
        fields = ["employee", "title", "category", "expires_on", "visible_to_employee", "file"]

    def validate_file(self, upload):
        limit = getattr(settings, "HR_DOCUMENT_MAX_BYTES", 20 * 1024 * 1024)
        if upload.size > limit:
            raise ValidationError(f"Choose a file no larger than {limit / (1024 * 1024):g} MB.")
        return upload

    def create(self, validated_data):
        upload = validated_data["file"]
        original_name = upload.name.replace("\\", "/").rsplit("/", 1)[-1]
        name = re.sub(r"[\x00-\x1f\x7f]", "", original_name).strip()
        item = EmployeeDocument(original_name=name or "document", **validated_data)
        try:
            with transaction.atomic():
                item.save()
        except Exception:
            if item.file._committed and item.file.name:
                item.file.storage.delete(item.file.name)
            raise
        return item


class DocumentEmployeeOptionSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = EmployeeProfile
        fields = ["id", "name", "employee_id"]


def download_document(request, item):
    try:
        stream = item.file.open("rb")
    except FileNotFoundError as exc:
        raise Http404("The document file is unavailable.") from exc
    try:
        SensitiveAccessLog.objects.create(
            user=request.user, employee=item.employee,
            kind="contract" if item.category == EmployeeDocument.Category.CONTRACT else "employee_document",
            ip_address=request.META.get("REMOTE_ADDR") or None,
        )
        response = FileResponse(
            stream, as_attachment=True, filename=item.original_name, content_type="application/octet-stream",
        )
    except Exception:
        stream.close()
        raise
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@method_decorator(never_cache, name="dispatch")
class EmployeeDocumentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin,
                              mixins.UpdateModelMixin, viewsets.GenericViewSet):
    permission_classes = [EmployeeDocumentPermission]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    serializer_class = EmployeeDocumentSerializer
    queryset = EmployeeDocument.objects.select_related("employee__user")
    filter_backends = [filters.SearchFilter, DjangoFilterBackend]
    filterset_fields = ["category", "employee"]
    search_fields = ["title", "employee__user__first_name", "employee__user__last_name", "employee__employee_id"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        categories = permitted_categories(self.request.user, write=self.action == "partial_update")
        return super().get_queryset().filter(category__in=categories)

    @extend_schema(request=EmployeeDocumentUploadSerializer, responses={201: EmployeeDocumentSerializer})
    def create(self, request):
        serializer = EmployeeDocumentUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data["category"] not in permitted_categories(request.user, write=True):
            raise PermissionDenied("Your role cannot upload this type of document.")
        item = serializer.save(uploaded_by=request.user)
        return Response(EmployeeDocumentSerializer(item).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=DocumentEmployeeOptionSerializer(many=True))
    @action(detail=False, filter_backends=[], pagination_class=None)
    def employees(self, request):
        people = EmployeeProfile.objects.select_related("user").order_by(
            "user__first_name", "user__last_name", "employee_id",
        )
        return Response(DocumentEmployeeOptionSerializer(people, many=True).data)

    @extend_schema(responses=OpenApiTypes.BINARY)
    @action(detail=True, filter_backends=[])
    def download(self, request, pk=None):
        return download_document(request, self.get_object())


def own_documents(user):
    if not user.is_authenticated:
        return EmployeeDocument.objects.none()
    return EmployeeDocument.objects.filter(employee__user=user, visible_to_employee=True).select_related("employee__user")


@method_decorator(never_cache, name="dispatch")
class MyDocumentsView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = EmployeeDocumentSerializer

    def get_queryset(self):
        return own_documents(self.request.user)


@method_decorator(never_cache, name="dispatch")
class MyDocumentDownloadView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    queryset = EmployeeDocument.objects.none()

    @extend_schema(responses=OpenApiTypes.BINARY)
    def get(self, request, pk):
        item = get_object_or_404(own_documents(request.user), pk=pk)
        return download_document(request, item)
