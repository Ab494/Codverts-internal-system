"""Read-only current revisions. Never grant access through an older submission."""
from django.db.models import Case, CharField, F, OuterRef, Q, Subquery, Value, When
from django.db.models.functions import Concat, Trim
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .employment_approvals import allowed, assigned_to, eligible, require
from .models import EmploymentApplicationAttempt, EmploymentChangeRevision


class Filters(serializers.Serializer):
    request_id = serializers.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    search = serializers.CharField(required=False, allow_blank=True, max_length=120)
    kind = serializers.ChoiceField(choices=EmploymentChangeRevision.Kind.choices, required=False)
    state = serializers.ChoiceField(choices=[
        "draft", "pending", "returned", "withdrawn", "rejected", "cancelled",
        "scheduled", "due", "applied", "blocked", "failed",
    ], required=False)
    scope = serializers.ChoiceField(choices=["all", "mine", "assigned"], default="all")


class RegisterRow(serializers.ModelSerializer):
    request_id = serializers.IntegerField(read_only=True)
    submission_id = serializers.IntegerField(source="submission.pk", allow_null=True, read_only=True)
    is_owner = serializers.SerializerMethodField()
    review_action = serializers.SerializerMethodField()

    def get_review_action(self, obj) -> str:
        user = self.context["request"].user
        if obj.state != "pending" or not eligible(user):
            return ""
        if user.pk in (obj.request.requester_id, obj.request.employee.user_id):
            return "override" if user.is_superuser else ""
        return "approve"

    def get_is_owner(self, obj) -> bool:
        return obj.request.requester_id == self.context["request"].user.pk

    reference = serializers.CharField(source="request.reference", read_only=True)
    employee = serializers.IntegerField(source="request.employee_id", read_only=True)
    staff_number = serializers.CharField(source="request.employee.employee_id", read_only=True)
    employee_name = serializers.CharField(read_only=True)
    state = serializers.CharField(read_only=True)
    requester_name = serializers.CharField(read_only=True)
    approver_name = serializers.CharField(read_only=True)

    class Meta:
        model = EmploymentChangeRevision
        fields = ("review_action", "request_id", "submission_id", "is_owner", "reference", "employee", "employee_name", "staff_number", "kind", "effective_from",
                  "number", "state", "requester_name", "approver_name")
        read_only_fields = fields


def full_name(path):
    return Trim(Concat(path + "__first_name", Value(" "), path + "__last_name", output_field=CharField()))


@method_decorator(never_cache, name="dispatch")
class EmploymentRegisterView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = RegisterRow
    queryset = EmploymentChangeRevision.objects.none()
    filter_backends = []

    @extend_schema(parameters=[Filters])
    def get(self, request, *args, **kwargs):
        if request.query_params.get("count_only") == "1":
            return Response({"count": self.get_queryset().count()})
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset
        user = self.request.user
        require(allowed(user, "view_records"))
        owner = allowed(user, "edit_records")
        reviewer = eligible(user)
        oversight = allowed(user, "view_employment_requests")
        require(owner or reviewer or oversight)
        form = Filters(data=self.request.query_params)
        form.is_valid(raise_exception=True)
        params = form.validated_data
        visible = Q(pk__in=[])
        if owner:
            owned = Q(request__requester=user)
            if not allowed(user, "submit_employment_changes"):
                owned &= Q(submission__isnull=True)
            visible |= owned
        if reviewer:
            visible |= assigned_to(user, "submission__") & Q(submission__isnull=False)
        if oversight:
            visible |= Q(submission__isnull=False)
        if params["scope"] == "mine":
            visible &= Q(request__requester=user)
        if params["scope"] == "assigned":
            require(reviewer)
            visible &= assigned_to(user, "submission__") & Q(submission__isnull=False, submission__decision__isnull=True)

        latest = EmploymentChangeRevision.objects.filter(
            request_id=OuterRef("request_id"),
        ).order_by("-number", "-pk").values("pk")[:1]
        attempt = EmploymentApplicationAttempt.objects.filter(
            submission__revision_id=OuterRef("pk"),
        ).order_by("-pk").values("result")[:1]
        rows = EmploymentChangeRevision.objects.filter(visible, pk=Subquery(latest)).select_related(
            "request__employee", "submission",
        ).defer("proposal", "comparison", "justification").annotate(
            employee_name=full_name("request__employee__user"),
            requester_name=full_name("request__requester"),
            approver_name=full_name("submission__decision__actor"),
        ).alias(last_result=Subquery(attempt)).annotate(
            state=Case(
                When(request__status="cancelled", then=Value("cancelled")),
                When(submission__isnull=True, then=Value("draft")),
                When(submission__decision__isnull=True, then=Value("pending")),
                When(last_result__isnull=False, then=F("last_result")),
                When(submission__decision__outcome="approved", effective_from__gt=timezone.localdate(),
                     then=Value("scheduled")),
                When(submission__decision__outcome="approved", then=Value("due")),
                default=F("submission__decision__outcome"), output_field=CharField(),
            ),
        )
        if term := params.get("search"):
            match = Q(employee_name__icontains=term) | Q(request__employee__employee_id__icontains=term)
            digits = term[3:]
            if term[:3].upper() == "EC-" and digits.isascii() and digits.isdigit() and int(digits) < 2**63:
                match |= Q(request_id=int(digits))
            rows = rows.filter(match)
        for field in ("request_id", "kind", "state"):
            if field in params:
                rows = rows.filter(**{field: params[field]})
        return rows.order_by("-request__updated_at", "-request_id")
