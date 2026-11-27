from datetime import datetime

from django.db import transaction
from django.db.models import F, Q, Value
from django.db.models.functions import Concat
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import has_code
from apps.organization.models import EmployeeProfile

from .models import LeavePolicy, LeaveType, TimeOffRequest
from .leave_notifications import notify_leave_decision, notify_leave_reviewer
from .self_service import direct_reports


class TimeOffSerializer(serializers.ModelSerializer):
    days = serializers.IntegerField(read_only=True)
    leave_type = serializers.SlugField(max_length=50)

    class Meta:
        model = TimeOffRequest
        fields = [
            "id", "start_date", "end_date", "days", "leave_type", "leave_type_name", "day_count",
            "reason", "status", "created_at",
        ]
        read_only_fields = ["id", "leave_type_name", "day_count", "status", "created_at"]

    def validate(self, attrs):
        if attrs["start_date"] < timezone.localdate():
            raise ValidationError({"start_date": "Choose today or a later date."})
        if attrs["end_date"] < attrs["start_date"]:
            raise ValidationError({"end_date": "Choose an end date on or after the start date."})
        return attrs


class TimeOffReviewSerializer(TimeOffSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_id = serializers.CharField(source="employee.employee_id", read_only=True)
    reviewed_by = serializers.SerializerMethodField()

    class Meta(TimeOffSerializer.Meta):
        fields = TimeOffSerializer.Meta.fields + ["employee_name", "employee_id", "reviewed_by", "decided_at"]
        read_only_fields = fields

    def get_reviewed_by(self, item) -> str:
        if item.decided_by is None:
            return ""
        return item.decided_by.full_name or item.decided_by.email


class TimeOffDecisionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[
        TimeOffRequest.Status.APPROVED, TimeOffRequest.Status.REJECTED,
    ])


def search_time_off(requests, value, *, employee_names=False):
    search = value.strip().casefold()
    if not search:
        return requests
    types = LeaveType.objects.filter(name__icontains=search).values("pk")
    statuses = [code for code, label in TimeOffRequest.Status.choices if search in label.casefold()]
    date_search = search
    try:
        date_search = datetime.strptime(search, "%d %b %Y").date().isoformat()
    except ValueError:
        pass
    matches = (
        Q(leave_type__in=types) | Q(leave_type_name__icontains=search) | Q(status__in=statuses)
        | Q(start_date__icontains=date_search) | Q(end_date__icontains=date_search)
    )
    if employee_names:
        requests = requests.alias(
            employee_name=Concat("employee__user__first_name", Value(" "), "employee__user__last_name")
        )
        matches |= Q(employee_name__icontains=search)
    return requests.filter(matches)


class TimeOffPagination(PageNumberPagination):
    page_size_query_param = "page_size"
    max_page_size = 100


@extend_schema(methods=["GET"], parameters=[
    OpenApiParameter("search", str, description="Search by leave type, status, or date."),
])
@method_decorator(never_cache, name="dispatch")
class MyTimeOffView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = TimeOffSerializer
    pagination_class = TimeOffPagination

    def get_queryset(self):
        if not self.request.user.is_authenticated:
            return TimeOffRequest.objects.none()
        requests = TimeOffRequest.objects.filter(employee__user=self.request.user)
        return search_time_off(requests, self.request.query_params.get("search", ""))

    def perform_create(self, serializer):
        with transaction.atomic():
            profile = EmployeeProfile.objects.select_for_update().filter(user=self.request.user).first()
            if profile is None or profile.employment_status == EmployeeProfile.EmploymentStatus.TERMINATED:
                raise PermissionDenied("You need a current employee profile to request time off.")

            dates = serializer.validated_data
            policy = LeavePolicy.objects.filter(
                leave_type_id=dates["leave_type"], leave_type__is_active=True,
                effective_from__lte=dates["start_date"],
            ).select_related("leave_type").first()
            if policy is None or not policy.applies_to(profile):
                raise ValidationError({"leave_type": "This leave type isn’t available for your start date."})
            days = policy.count_days(dates["start_date"], dates["end_date"])
            if days == 0:
                raise ValidationError({"end_date": "Choose a date range that includes a working day."})
            if profile.time_off_requests.exclude(status=TimeOffRequest.Status.REJECTED).filter(
                start_date__lte=dates["end_date"], end_date__gte=dates["start_date"]
            ).exists():
                raise ValidationError({
                    "non_field_errors": "These dates overlap another time off request. Choose different dates.",
                })
            item = serializer.save(
                employee=profile, leave_type_name=policy.leave_type.name,
                day_count=policy.day_count, charged_days=days,
            )
            notify_leave_reviewer(item, profile)


def review_requests(user, scope):
    if not user.is_authenticated:
        return TimeOffRequest.objects.none()
    requests = TimeOffRequest.objects.exclude(employee__user=user).exclude(
        employee__employment_status=EmployeeProfile.EmploymentStatus.TERMINATED
    )
    if scope == "team":
        reports = direct_reports(user)
        if not reports.exists():
            raise PermissionDenied("You don’t have any current team members to approve for.")
        return requests.filter(employee__in=reports)
    if scope == "hr":
        if not has_code(user, "people.approve_time_off"):
            raise PermissionDenied("You don’t have access to review time off for HR.")
        return requests.filter(
            Q(employee__supervisor__isnull=True)
            | Q(employee__supervisor__is_active=False)
            | Q(employee__supervisor_id=F("employee__user_id"))
        )
    raise NotFound()


@extend_schema(parameters=[
    OpenApiParameter("view", str, enum=["reviewed"], description="Show HR decision history."),
    OpenApiParameter("search", str, description="Search HR requests by name, leave type, status, or date."),
])
@method_decorator(never_cache, name="dispatch")
class TimeOffReviewView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = TimeOffReviewSerializer
    pagination_class = TimeOffPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TimeOffRequest.objects.none()
        scope = self.kwargs["scope"]
        requests = review_requests(self.request.user, scope)
        if self.request.query_params.get("view") == "reviewed":
            if scope != "hr":
                raise NotFound()
            requests = TimeOffRequest.objects.filter(
                Q(pk__in=requests.values("pk")) | Q(decided_by=self.request.user)
            ).filter(
                status__in=[TimeOffRequest.Status.APPROVED, TimeOffRequest.Status.REJECTED]
            ).select_related("employee__user", "decided_by").order_by(F("decided_at").desc(nulls_last=True), "-pk")
        else:
            requests = requests.filter(status=TimeOffRequest.Status.WAITING).select_related("employee__user")
        if scope == "hr":
            return search_time_off(requests, self.request.query_params.get("search", ""), employee_names=True)
        return requests


@method_decorator(never_cache, name="dispatch")
class TimeOffDecisionView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = TimeOffDecisionSerializer
    queryset = TimeOffRequest.objects.none()

    @extend_schema(responses=TimeOffReviewSerializer)
    def post(self, request, scope, pk):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            queryset = review_requests(request.user, scope).select_for_update(of=("self",))
            item = get_object_or_404(queryset, pk=pk)
            if item.status != TimeOffRequest.Status.WAITING:
                raise ValidationError({"non_field_errors": "Someone has already reviewed this request."})
            item.status = serializer.validated_data["status"]
            item.decided_by = request.user
            item.decided_at = timezone.now()
            item.save(update_fields=["status", "decided_by", "decided_at"])
            notify_leave_decision(item)
        return Response(TimeOffReviewSerializer(item).data)
