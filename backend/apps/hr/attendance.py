from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django_filters import DateFilter, FilterSet
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import filters, mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.accounts.permissions import has_code
from apps.organization.models import EmployeeProfile

from .models import AttendanceRecord


class CanManageAttendance(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and has_code(request.user, "people.manage_attendance")


class AttendanceFilter(FilterSet):
    date = DateFilter(field_name="started_at", lookup_expr="date")

    class Meta:
        model = AttendanceRecord
        fields = ["date"]


class AttendanceSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    duration_seconds = serializers.IntegerField(read_only=True)
    source_label = serializers.CharField(source="get_source_display", read_only=True)

    class Meta:
        model = AttendanceRecord
        fields = [
            "id", "employee", "employee_name", "employee_code", "started_at", "ended_at",
            "duration_seconds", "source", "source_label",
        ]
        read_only_fields = ["id", "source"]

    def validate(self, attrs):
        if attrs["ended_at"] <= attrs["started_at"]:
            raise ValidationError({"ended_at": "Clock-out must be after clock-in. Check the times and dates."})
        return attrs

    def check_overlap(self, attrs):
        employee = get_object_or_404(EmployeeProfile.objects.select_for_update(), pk=attrs["employee"].pk)
        overlaps = employee.attendance_records.filter(
            started_at__lt=attrs["ended_at"], ended_at__gt=attrs["started_at"],
        )
        if self.instance is not None:
            overlaps = overlaps.exclude(pk=self.instance.pk)
        if overlaps.exists():
            raise ValidationError({"non_field_errors": "This employee already has an entry that overlaps these times."})

    def create(self, validated_data):
        self.check_overlap(validated_data)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        self.check_overlap(validated_data)
        return super().update(instance, validated_data)


class AttendanceEmployeeSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = EmployeeProfile
        fields = ["id", "name", "employee_id"]


@method_decorator(never_cache, name="dispatch")
class AttendanceViewSet(mixins.ListModelMixin, mixins.CreateModelMixin,
                        mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    permission_classes = [CanManageAttendance]
    queryset = AttendanceRecord.objects.select_related("employee__user")
    serializer_class = AttendanceSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_class = AttendanceFilter
    search_fields = ["employee__employee_id", "employee__user__first_name", "employee__user__last_name"]
    http_method_names = ["get", "post", "put", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action == "update":
            return queryset.select_for_update(of=("self",))
        return queryset

    @transaction.atomic
    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    @extend_schema(responses=AttendanceEmployeeSerializer(many=True))
    @action(detail=False, filter_backends=[], pagination_class=None)
    def employees(self, request):
        people = EmployeeProfile.objects.select_related("user").order_by(
            "user__first_name", "user__last_name", "employee_id",
        )
        return Response(AttendanceEmployeeSerializer(people, many=True).data)
