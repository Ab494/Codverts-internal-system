from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import has_code
from apps.organization.models import EmployeeProfile

from .models import LeavePolicy, LeaveType


def leave_types_with_effective_rules(on, *, active_only=False):
    types = LeaveType.objects.filter(is_active=True) if active_only else LeaveType.objects.all()
    return types.prefetch_related(Prefetch(
        "policies", queryset=LeavePolicy.objects.filter(effective_from__lte=on),
        to_attr="effective_rules",
    ))


class CanManageLeavePolicies(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and has_code(request.user, "people.manage_leave_policy")


class PolicyRuleSerializer(serializers.ModelSerializer):
    employment_types = serializers.ListField(
        child=serializers.ChoiceField(choices=EmployeeProfile.EmploymentType.choices),
        allow_empty=True,
    )

    class Meta:
        model = LeavePolicy
        fields = ["effective_from", "day_count", "employment_types", "annual_allowance_days"]

    def validate_employment_types(self, values):
        return list(dict.fromkeys(values))


class LeaveTypeSerializer(serializers.ModelSerializer):
    rules = PolicyRuleSerializer(source="policies", many=True, read_only=True)
    rule = PolicyRuleSerializer(write_only=True)

    class Meta:
        model = LeaveType
        fields = ["code", "name", "is_active", "rules", "rule"]
        read_only_fields = ["code", "rules"]

    def create(self, validated_data):
        rule = validated_data.pop("rule")
        code = slugify(validated_data["name"])[:50]
        if not code:
            raise ValidationError({"name": "Use a name with at least one letter or number."})
        try:
            with transaction.atomic():
                item = LeaveType.objects.create(code=code, **validated_data)
                item.policies.create(**rule)
        except IntegrityError:
            raise ValidationError({"name": "A leave type with a similar name already exists."}) from None
        return item

    @transaction.atomic
    def update(self, instance, validated_data):
        rule = validated_data.pop("rule")
        instance = LeaveType.objects.select_for_update().get(pk=instance.pk)
        instance = super().update(instance, validated_data)
        effective_from = rule.pop("effective_from")
        instance.policies.update_or_create(effective_from=effective_from, defaults=rule)
        return instance


@method_decorator(never_cache, name="dispatch")
class LeaveTypeListView(generics.ListCreateAPIView):
    permission_classes = [CanManageLeavePolicies]
    serializer_class = LeaveTypeSerializer
    queryset = LeaveType.objects.prefetch_related("policies")
    pagination_class = None


@method_decorator(never_cache, name="dispatch")
class LeaveTypeUpdateView(generics.UpdateAPIView):
    permission_classes = [CanManageLeavePolicies]
    serializer_class = LeaveTypeSerializer
    queryset = LeaveType.objects.all()
    lookup_field = "code"
    http_method_names = ["put", "options"]


class AvailableLeaveTypeSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    day_count = serializers.ChoiceField(choices=LeavePolicy.DayCount.choices)


@extend_schema(parameters=[OpenApiParameter("start_date", {"type": "string", "format": "date"})])
@method_decorator(never_cache, name="dispatch")
class AvailableLeaveTypesView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AvailableLeaveTypeSerializer
    queryset = LeaveType.objects.none()
    pagination_class = None

    def list(self, request, *args, **kwargs):
        employee = get_object_or_404(EmployeeProfile, user=request.user)
        if employee.employment_status == EmployeeProfile.EmploymentStatus.TERMINATED:
            raise PermissionDenied("You need a current employee profile to request leave.")
        raw_date = request.query_params.get("start_date")
        on = serializers.DateField().run_validation(raw_date) if raw_date else timezone.localdate()
        types = leave_types_with_effective_rules(on, active_only=True)
        options = [
            {"code": item.code, "name": item.name, "day_count": item.effective_rules[0].day_count}
            for item in types
            if item.effective_rules and item.effective_rules[0].applies_to(employee)
        ]
        return Response(self.get_serializer(options, many=True).data)
