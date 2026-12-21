"""HR position register. A position can have many employees and no defined capacity."""

from django.db.models import Count, IntegerField, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce, Lower
from django.utils import timezone
from django.utils.cache import patch_cache_control
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import serializers, viewsets
from rest_framework.permissions import BasePermission

from apps.accounts.permissions import has_code
from apps.organization.models import EmployeeProfile

from .models import EmploymentRecord, Position


class CanReadPositionRegister(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return (
            user.is_authenticated and user.is_active
            and has_code(user, "people.view_records")
            and has_code(user, "people.manage_positions")
        )


class RegisterFilters(serializers.Serializer):
    search = serializers.CharField(required=False, max_length=120, allow_blank=True)
    department = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    scope = serializers.ChoiceField(choices=["all", "global", "department"], default="all")
    status = serializers.ChoiceField(choices=["all", "active", "inactive"], default="all")
    assigned = serializers.ChoiceField(choices=["all", "yes", "no"], default="all")

    def validate(self, attrs):
        if attrs["scope"] == "global" and "department" in attrs:
            raise serializers.ValidationError({"department": "Global positions have no department."})
        return attrs


class PositionRow(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", allow_null=True, read_only=True)
    current_assignments = serializers.IntegerField(read_only=True)
    as_of = serializers.DateField(read_only=True)

    class Meta:
        model = Position
        fields = (
            "id", "title", "description", "department", "department_name",
            "is_active", "current_assignments", "as_of", "updated_at",
        )
        read_only_fields = fields


def register_rows(today):
    # Resolve across ALL positions and statuses first. Filtering before resolving
    # the latest record would restore former assignments after moves or exits.
    latest = EmploymentRecord.objects.filter(
        employee_id=OuterRef("employee_id"), effective_from__lte=today,
    ).order_by("-effective_from", "-pk").values("pk")[:1]
    occupants = (
        EmploymentRecord.objects.filter(
            position_id=OuterRef("pk"), effective_from__lte=today, pk=Subquery(latest),
        )
        .exclude(status=EmployeeProfile.EmploymentStatus.TERMINATED)
        .order_by().values("position_id").annotate(total=Count("pk")).values("total")
    )
    return (
        Position.objects.select_related("department")
        .annotate(
            current_assignments=Coalesce(Subquery(occupants, output_field=IntegerField()), 0),
            as_of=Value(today),
        )
        .order_by(Lower("title"), Lower("department__name"), "pk")
    )


@extend_schema_view(list=extend_schema(parameters=[RegisterFilters]))
class PositionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PositionRow
    permission_classes = [CanReadPositionRegister]
    filter_backends = []
    queryset = Position.objects.none()

    def get_queryset(self):
        rows = register_rows(timezone.localdate())
        if self.action != "list":
            return rows
        filters = RegisterFilters(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        params = filters.validated_data
        if term := params.get("search"):
            rows = rows.filter(Q(title__icontains=term) | Q(department__name__icontains=term))
        if "department" in params:
            rows = rows.filter(department_id=params["department"])
        if params["scope"] != "all":
            rows = rows.filter(department__isnull=params["scope"] == "global")
        if params["status"] != "all":
            rows = rows.filter(is_active=params["status"] == "active")
        if params["assigned"] == "yes":
            rows = rows.filter(current_assignments__gt=0)
        elif params["assigned"] == "no":
            rows = rows.filter(current_assignments=0)
        return rows

    def finalize_response(self, request, response, *args, **kwargs):
        result = super().finalize_response(request, response, *args, **kwargs)
        patch_cache_control(result, private=True, no_store=True)
        return result
