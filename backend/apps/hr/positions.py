"""HR position register. A position can have many employees and optional capacity."""

from django.db.models import Count, IntegerField, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce, Lower
from django.utils import timezone
from django.utils.cache import patch_cache_control
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.permissions import BasePermission

from apps.accounts.permissions import has_code
from apps.organization.models import Department, EmployeeProfile

from .position_assignments import AssignmentRow, assignment_details
from .position_lifecycle import CreatePosition, EditPosition, Transition, change_position, create_position
from .models import EmploymentRecord, Position, PositionCapacity
from .position_capacity import CapacityChange, CapacityHistory, authorize, balance, forecast


class CanReadPositionRegister(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return (
            user.is_authenticated and user.is_active
            and has_code(user, "people.view_records")
            and has_code(user, "people.manage_positions")
        )


class PositionDepartment(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ("id", "name")
        read_only_fields = fields


class PositionOptions(serializers.Serializer):
    departments = PositionDepartment(many=True, read_only=True)


class RegisterFilters(serializers.Serializer):
    project_on = serializers.DateField(required=False)
    search = serializers.CharField(required=False, max_length=120, allow_blank=True)
    department = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    scope = serializers.ChoiceField(choices=["all", "global", "department"], default="all")
    status = serializers.ChoiceField(choices=["all", "active", "inactive"], default="all")
    assigned = serializers.ChoiceField(choices=["all", "yes", "no"], default="all")

    def validate(self, attrs):
        if attrs["scope"] == "global" and "department" in attrs:
            raise serializers.ValidationError({"department": "Global positions have no department."})
        return attrs


class Projection(serializers.Serializer):
    project_on = serializers.DateField()
    incoming = serializers.IntegerField()
    outgoing = serializers.IntegerField()
    occupied = serializers.IntegerField()
    vacant = serializers.IntegerField(allow_null=True)
    over_capacity = serializers.IntegerField(allow_null=True)


class PositionRow(serializers.ModelSerializer):
    position_code = serializers.CharField(read_only=True)
    capacity_version = serializers.IntegerField(read_only=True)
    authorized_headcount = serializers.IntegerField(read_only=True, allow_null=True)
    vacant = serializers.IntegerField(read_only=True, allow_null=True)
    over_capacity = serializers.IntegerField(read_only=True, allow_null=True)
    projection = Projection(read_only=True, allow_null=True)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        limit = instance.authorized_headcount
        data.update(balance(limit, instance.current_assignments))
        if plan := self.context.get("plan"):
            day, incoming, outgoing, totals = plan
            pk = instance.pk
            count = totals[pk]
            data["projection"] = {
                "project_on": day.isoformat(), "incoming": incoming[pk], "outgoing": outgoing[pk],
                "occupied": count, **balance(limit, count),
            }
        return data

    department_name = serializers.CharField(source="department.name", allow_null=True, read_only=True)
    current_assignments = serializers.IntegerField(read_only=True)
    as_of = serializers.DateField(read_only=True)

    class Meta:
        model = Position
        fields = (
            "id", "title", "description", "department", "department_name",
            "position_code", "capacity_version", "authorized_headcount", "vacant", "over_capacity", "projection",
            "is_active", "current_assignments", "as_of", "updated_at",
        )
        read_only_fields = fields


def current_records(today):
    # Resolve across ALL positions and statuses first. Filtering before resolving
    # the latest record would restore former assignments after moves or exits.
    latest = EmploymentRecord.objects.filter(
        employee_id=OuterRef("employee_id"), effective_from__lte=today,
    ).order_by("-effective_from", "-pk").values("pk")[:1]
    return EmploymentRecord.objects.filter(
        effective_from__lte=today, pk=Subquery(latest),
    ).exclude(status=EmployeeProfile.EmploymentStatus.TERMINATED)


def register_rows(today):
    occupants = (
        current_records(today).filter(position_id=OuterRef("pk"))
        .order_by().values("position_id").annotate(total=Count("pk")).values("total")
    )
    capacity = PositionCapacity.objects.filter(position_id=OuterRef("pk")).order_by("-version")
    return (
        Position.objects.select_related("department")
        .annotate(
            current_assignments=Coalesce(Subquery(occupants, output_field=IntegerField()), 0),
            as_of=Value(today),
            capacity_version=Coalesce(Subquery(capacity.values("version")[:1]), 0),
            authorized_headcount=Subquery(capacity.values("authorized_headcount")[:1]),
        )
        .order_by(Lower("title"), Lower("department__name"), "pk")
    )


@extend_schema_view(list=extend_schema(parameters=[RegisterFilters]))
class PositionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PositionRow
    permission_classes = [CanReadPositionRegister]
    filter_backends = []
    queryset = Position.objects.none()

    lookup_value_regex = "[0-9]{1,18}"

    @extend_schema(responses=PositionOptions)
    @action(detail=False, methods=["get"], pagination_class=None)
    def departments(self, request):
        # Match the scope accepted by CreatePosition, even before the first hire.
        rows = Department.objects.only("id", "name").order_by(Lower("name"), "pk")
        return Response(PositionOptions({"departments": rows}).data)

    @extend_schema(responses=AssignmentRow(many=True))
    @action(detail=True, methods=["get"])
    def assignments(self, request, pk=None):
        position = self.get_object()
        rows = current_records(self.today).filter(position=position).select_related(
            "employee__user", "department",
        ).order_by("employee__employee_id", "employee_id")
        page = self.paginate_queryset(rows)
        data = assignment_details(
            list(rows) if page is None else page, position.pk, self.today,
            has_code(request.user, "people.view_employment_requests"),
        )
        return Response(data) if page is None else self.get_paginated_response(data)

    def _write(self, request, form_type, pk=None):
        form = form_type(data=request.data)
        form.is_valid(raise_exception=True)
        if pk is None:
            job = create_position(request.user, **form.validated_data)
        else:
            job = change_position(request.user, pk, self.action, **form.validated_data)
        row = register_rows(timezone.localdate()).get(pk=job.pk)
        return Response(PositionRow(row).data, status=201 if pk is None else 200)

    @extend_schema(request=CreatePosition, responses={201: PositionRow})
    @action(detail=False, methods=["post"])
    def add(self, request):
        return self._write(request, CreatePosition)

    @extend_schema(request=EditPosition, responses=PositionRow)
    @action(detail=True, methods=["post"])
    def edit(self, request, pk=None):
        return self._write(request, EditPosition, pk)

    @extend_schema(request=Transition, responses=PositionRow)
    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        return self._write(request, Transition, pk)

    @extend_schema(request=Transition, responses=PositionRow)
    @action(detail=True, methods=["post"])
    def reactivate(self, request, pk=None):
        return self._write(request, Transition, pk)

    @extend_schema(request=CapacityChange, responses={201: CapacityHistory})
    @action(detail=True, methods=["post"])
    def capacity(self, request, pk=None):
        form = CapacityChange(data=request.data)
        form.is_valid(raise_exception=True)
        revision = authorize(pk, request.user, **form.validated_data)
        return Response(CapacityHistory(revision).data, status=201)

    @extend_schema(responses=CapacityHistory(many=True))
    @action(detail=True, methods=["get"], url_path="capacity-history")
    def capacity_history(self, request, pk=None):
        rows = self.get_object().capacity_revisions.select_related("recorded_by")
        page = self.paginate_queryset(rows)
        if page is not None:
            return self.get_paginated_response(CapacityHistory(page, many=True).data)
        return Response(CapacityHistory(rows, many=True).data)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.action == "list" and getattr(self, "project_on", None):
            context["plan"] = (self.project_on, *forecast(self.today, self.project_on))
        return context

    def get_queryset(self):
        self.today = timezone.localdate()
        rows = register_rows(self.today)
        if self.action != "list":
            return rows
        filters = RegisterFilters(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        params = filters.validated_data
        self.project_on = params.get("project_on")
        if self.project_on:
            if not has_code(self.request.user, "people.view_employment_requests"):
                raise PermissionDenied("Employment request visibility is required for forecasts.")
            if self.project_on <= self.today:
                raise serializers.ValidationError({"project_on": "Choose a future date."})
        if term := params.get("search"):
            match = Q(title__icontains=term) | Q(department__name__icontains=term)
            digits = term[4:]
            if term[:4].upper() == "POS-" and digits.isascii() and digits.isdigit() and int(digits) < 2**63:
                match |= Q(pk=int(digits))
            rows = rows.filter(match)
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
