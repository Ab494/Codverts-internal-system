from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django_filters import ChoiceFilter, FilterSet
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import filters, mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.accounts.permissions import has_code

from .models import EmployeeDocument, EmploymentContract


class ContractPermission(BasePermission):
    def has_permission(self, request, view):
        if has_code(request.user, "people.manage_contracts"):
            return True
        return view.action in ("list", "retrieve") and has_code(request.user, "people.view_contracts")


class ContractFilter(FilterSet):
    status = ChoiceFilter(
        choices=[*EmploymentContract.Status.choices, ("ending_soon", "Ending in the next 30 days")],
        method="filter_status",
    )

    class Meta:
        model = EmploymentContract
        fields = ["status", "employee"]

    def filter_status(self, queryset, name, value):
        today = timezone.localdate()
        if value == "ending_soon":
            return queryset.filter(start_date__lte=today, end_date__range=(today, today + timedelta(days=30)))
        if value == EmploymentContract.Status.SCHEDULED:
            return queryset.filter(start_date__gt=today)
        if value == EmploymentContract.Status.EXPIRED:
            return queryset.filter(end_date__lt=today)
        return queryset.filter(start_date__lte=today).filter(Q(end_date__isnull=True) | Q(end_date__gte=today))


class EmploymentContractSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    status = serializers.ChoiceField(choices=EmploymentContract.Status.choices, read_only=True)
    signed_document = serializers.PrimaryKeyRelatedField(
        queryset=EmployeeDocument.objects.filter(category=EmployeeDocument.Category.CONTRACT),
        required=False, allow_null=True,
    )
    signed_document_title = serializers.CharField(source="signed_document.title", read_only=True, default="")
    signed_document_name = serializers.CharField(source="signed_document.original_name", read_only=True, default="")

    class Meta:
        model = EmploymentContract
        fields = [
            "id", "employee", "employee_name", "employee_code", "kind", "kind_label",
            "start_date", "end_date", "status", "signed_document", "signed_document_title", "signed_document_name",
        ]

    def validate(self, attrs):
        employee = attrs.get("employee", getattr(self.instance, "employee", None))
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        document = attrs.get("signed_document", getattr(self.instance, "signed_document", None))
        if end is not None and end < start:
            raise ValidationError({"end_date": "Choose an end date on or after the start date."})
        if document is not None and document.employee_id != employee.pk:
            raise ValidationError({"signed_document": "Choose a contract document for this employee."})
        return attrs


class SignedDocumentOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmployeeDocument
        fields = ["id", "title"]


@method_decorator(never_cache, name="dispatch")
class EmploymentContractViewSet(
    mixins.ListModelMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin, viewsets.GenericViewSet,
):
    permission_classes = [ContractPermission]
    serializer_class = EmploymentContractSerializer
    queryset = EmploymentContract.objects.select_related("employee__user", "signed_document")
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_class = ContractFilter
    search_fields = ["employee__user__first_name", "employee__user__last_name", "employee__employee_id"]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    @extend_schema(
        parameters=[OpenApiParameter("employee", int, required=True)],
        responses=SignedDocumentOptionSerializer(many=True),
    )
    @action(detail=False, url_path="signed-documents", filter_backends=[], pagination_class=None)
    def signed_documents(self, request):
        employee = serializers.IntegerField(min_value=1).run_validation(request.query_params.get("employee"))
        options = EmployeeDocument.objects.filter(employee_id=employee, category=EmployeeDocument.Category.CONTRACT)
        return Response(SignedDocumentOptionSerializer(options, many=True).data)
