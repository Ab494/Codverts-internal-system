"""Named employment review. Apply due approvals and reserve future changes."""
from django.db import connection, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import generics, mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import RolePermission, User
from apps.accounts.permissions import has_code
from apps.organization.models import EmployeeProfile

from .documents import permitted_categories
from .employment_drafts import (
    CancelInput, DraftConflict, DraftProposal, RevisionOutput, StrictInput, review_state,
)
from .employment_preview import EmploymentPreviewSerializer, preview_employment
from .position_lifecycle import lock_proposed_position
from .models import (
    EmploymentApprovalRoute, EmploymentChangeRequest, EmploymentDecision,
    EmploymentReviewHold, EmploymentSubmission,
)

Outcome = EmploymentDecision.Outcome


def allowed(user, *actions):
    return user.is_active and all(has_code(user, "people." + name) for name in actions)


def eligible(user):
    return user is not None and allowed(user, "view_records", "approve_employment_changes")


def require(condition):
    if not condition:
        raise PermissionDenied()


class RouteInput(StrictInput):
    expected_route = serializers.IntegerField(required=False, min_value=0, max_value=9223372036854775807)
    primary = serializers.IntegerField(min_value=1, max_value=9223372036854775807)
    alternate = serializers.IntegerField(min_value=1, max_value=9223372036854775807, allow_null=True)


class RouteOutput(serializers.ModelSerializer):
    class Meta:
        model = EmploymentApprovalRoute
        fields = ("id", "primary", "alternate", "configured_by", "created_at")


def route_person(user):
    if user is None:
        return None
    name = f"{user.first_name} {user.last_name}".strip()
    return {"id": user.pk, "label": f"{name or 'User'} #{user.pk}"}


def route_settings():
    # Approval is a sensitive grant. Narrow the pool before checking both permissions.
    granted = RolePermission.objects.filter(code="people.approve_employment_changes")
    pool = User.objects.filter(is_active=True).filter(
        Q(is_superuser=True) | Q(roles__in=granted.values("role_id"))
    ).distinct().order_by("first_name", "last_name", "pk")
    recent = EmploymentApprovalRoute.objects.select_related("primary", "alternate", "configured_by")[:10]
    return {
        "history": [{
            "id": row.pk, "primary": route_person(row.primary), "alternate": route_person(row.alternate),
            "configured_by": route_person(row.configured_by), "created_at": row.created_at,
        } for row in recent],
        "candidates": [route_person(user) for user in pool if eligible(user)],
    }


@method_decorator(never_cache, name="dispatch")
class EmploymentRouteView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]
    serializer_class = RouteInput

    @extend_schema(responses={200: RouteOutput})
    def get(self, request):
        require(allowed(request.user, "manage_approval_flows"))
        if request.query_params.get("settings") == "1":
            return Response(route_settings())
        route = EmploymentApprovalRoute.objects.first()
        if not route:
            return Response(status=204)
        return Response(RouteOutput(route).data)

    @extend_schema(responses={201: RouteOutput})
    @transaction.atomic
    def post(self, request):
        require(allowed(request.user, "manage_approval_flows"))
        form = self.get_serializer(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        # Serialize even the first configuration, when no row exists to lock.
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(45005, 1)")
        if "expected_route" in data:
            current = EmploymentApprovalRoute.objects.first()
            if data["expected_route"] != (current.pk if current else 0):
                raise DraftConflict("Approval settings changed. Reload settings and review the latest route.")
            if current and (current.primary_id, current.alternate_id) == (data["primary"], data["alternate"]):
                raise serializers.ValidationError({"detail": "This approval route is already in use."})
        ids = [pk for pk in (data["primary"], data["alternate"]) if pk is not None]
        users = User.objects.in_bulk(ids)
        if len(users) != len(ids) or not all(eligible(user) for user in users.values()):
            raise serializers.ValidationError({"detail": "Choose distinct active employment approvers."})
        route = EmploymentApprovalRoute.objects.create(
            primary_id=data["primary"], alternate_id=data["alternate"], configured_by=request.user,
        )
        return Response(RouteOutput(route).data, status=201)


def recheck(employee, revision, viewer):
    form = DraftProposal(data=revision.proposal)
    form.is_valid(raise_exception=True)
    comparison = EmploymentPreviewSerializer(preview_employment(employee, form.validated_data)).data
    if comparison != revision.comparison or revision.base_record_id != comparison["base_record_id"]:
        raise DraftConflict("The employment comparison changed. Refresh and revise the proposal.")
    categories = permitted_categories(viewer)
    for link in revision.evidence.select_related("document"):
        if link.document.employee_id != employee.pk or link.document.category not in categories:
            raise PermissionDenied("Access to all supporting documents is required.")


def bump(draft):
    draft.version += 1
    draft.save(update_fields=["version", "updated_at"])


def application_status(submission, outcome):
    if outcome != Outcome.APPROVED:
        return None
    attempts = list(submission.attempts.all())
    if attempts:
        return attempts[0].result
    return "scheduled" if submission.revision.effective_from > timezone.localdate() else "due"


class DecisionOutput(serializers.ModelSerializer):
    application_status = serializers.SerializerMethodField()

    def get_application_status(self, obj) -> str | None:
        return application_status(obj.submission, obj.outcome)

    class Meta:
        model = EmploymentDecision
        fields = ("actor", "outcome", "comment", "decided_at", "application_status")


class ReviewSummary(serializers.ModelSerializer):
    reference = serializers.CharField(source="revision.request.reference")
    employee = serializers.IntegerField(source="revision.request.employee_id")
    requester = serializers.IntegerField(source="revision.request.requester_id")
    version = serializers.IntegerField(source="revision.request.version")
    state = serializers.SerializerMethodField()

    application_status = serializers.SerializerMethodField()

    def get_application_status(self, obj) -> str | None:
        return application_status(obj, self.get_state(obj))

    def get_state(self, obj) -> str:
        decision = getattr(obj, "decision", None)
        return decision.outcome if decision else "pending"

    class Meta:
        model = EmploymentSubmission
        fields = ("id", "reference", "employee", "requester", "version", "revision",
                  "route", "approver", "skipped_primary", "submitted_at", "state", "application_status")


class ReviewEvent(serializers.ModelSerializer):
    number = serializers.IntegerField(source="revision.number")
    reviewer = serializers.SerializerMethodField()
    is_reviewer = serializers.SerializerMethodField()

    decision = DecisionOutput(read_only=True, allow_null=True)

    def get_is_reviewer(self, obj) -> bool:
        return obj.approver_id == self.context["request"].user.pk

    def get_reviewer(self, obj) -> str:
        return route_person(obj.approver)["label"]

    class Meta:
        model = EmploymentSubmission
        fields = ("number", "reviewer", "is_reviewer", "skipped_primary", "submitted_at", "decision")


class ReviewDetail(ReviewSummary):
    history = serializers.SerializerMethodField()

    @extend_schema_field(ReviewEvent(many=True))
    def get_history(self, obj):
        # Repeat the viewer's scope for each submission. An older link cannot reveal later revisions.
        visible = self.context["view"].get_queryset().filter(
            revision__request_id=obj.revision.request_id, revision__number__lte=obj.revision.number,
        ).select_related("approver").order_by("-revision__number")
        return ReviewEvent(visible, many=True, context=self.context).data

    revision = RevisionOutput(read_only=True)
    decision = DecisionOutput(read_only=True, allow_null=True)

    class Meta(ReviewSummary.Meta):
        fields = ReviewSummary.Meta.fields + ("decision", "history")


class DecisionInput(CancelInput):
    outcome = serializers.ChoiceField(choices=[Outcome.APPROVED, Outcome.RETURNED, Outcome.REJECTED])
    comment = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if attrs["outcome"] in (Outcome.RETURNED, Outcome.REJECTED) and not attrs["comment"]:
            raise serializers.ValidationError({"comment": "Explain the decision."})
        return attrs


class ReviewAccess:
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]
    filter_backends = []


@method_decorator(never_cache, name="dispatch")
class SubmitEmploymentView(ReviewAccess, generics.GenericAPIView):
    serializer_class = CancelInput

    @extend_schema(responses={201: ReviewSummary})
    @transaction.atomic
    def post(self, request, employee_id, pk):
        require(allowed(request.user, "view_records", "edit_records", "submit_employment_changes"))
        form = self.get_serializer(data=request.data)
        form.is_valid(raise_exception=True)
        employee = get_object_or_404(EmployeeProfile.objects.select_for_update(), pk=employee_id)
        draft = get_object_or_404(
            EmploymentChangeRequest.objects.select_for_update(), employee=employee, requester=request.user, pk=pk,
        )
        revision = draft.revisions.first()
        if (draft.version != form.validated_data["version"] or draft.status != "draft"
                or not revision or review_state(revision) != "draft"):
            raise DraftConflict("Reload the request. Returned or withdrawn proposals need a new revision.")
        if EmploymentReviewHold.objects.filter(employee=employee).exists():
            raise DraftConflict("This employee has a pending or approved change awaiting application.")
        lock_proposed_position(revision.proposal)
        recheck(employee, revision, request.user)
        route = EmploymentApprovalRoute.objects.select_related("primary", "alternate").first()
        if not route:
            raise DraftConflict("Configure the employment approval route first.")
        excluded = {request.user.pk, employee.user_id}
        skip = route.primary_id in excluded
        reviewer = route.alternate if skip else route.primary
        if not eligible(reviewer) or reviewer.pk in excluded:
            raise DraftConflict("An eligible independent approver is required.")
        submission = EmploymentSubmission.objects.create(
            revision=revision, route=route, approver=reviewer, skipped_primary=skip,
        )
        EmploymentReviewHold.objects.create(employee=employee, submission=submission)
        bump(draft)
        # The reverse relation on the revision can cache a pre-lock request instance.
        submission.refresh_from_db()
        return Response(ReviewSummary(submission).data, status=201)


@method_decorator(never_cache, name="dispatch")
class EmploymentReviewViewSet(ReviewAccess, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = EmploymentSubmission.objects.none()
    lookup_value_regex = "[0-9]+"

    def get_serializer_class(self):
        return {"decide": DecisionInput, "withdraw": CancelInput, "retrieve": ReviewDetail}.get(
            self.action, ReviewSummary
        )

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset
        user = self.request.user
        require(allowed(user, "view_records"))
        rows = EmploymentSubmission.objects.select_related("revision__request", "decision").prefetch_related("attempts")
        if not allowed(user, "view_employment_requests"):
            scope = Q(pk__in=[])
            if allowed(user, "edit_records", "submit_employment_changes"):
                scope |= Q(revision__request__requester=user)
            if eligible(user):
                scope |= Q(approver=user)
            rows = rows.filter(scope)
        return rows

    @extend_schema(responses={200: DecisionOutput})
    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None):
        require(eligible(request.user))
        return self._finish(request, pk, withdraw=False)

    @extend_schema(responses={200: DecisionOutput})
    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        require(allowed(request.user, "view_records", "edit_records", "submit_employment_changes"))
        return self._finish(request, pk, withdraw=True)

    @transaction.atomic
    def _finish(self, request, pk, *, withdraw):
        form = self.get_serializer(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        scope = {"revision__request__requester": request.user} if withdraw else {"approver": request.user}
        target = get_object_or_404(EmploymentSubmission.objects.filter(**scope), pk=pk)
        employee = EmployeeProfile.objects.select_for_update().get(pk=target.revision.request.employee_id)
        draft = EmploymentChangeRequest.objects.select_for_update().get(pk=target.revision.request_id)
        if not withdraw:
            require(request.user.pk not in (draft.requester_id, employee.user_id))
        if (draft.version != data["version"] or draft.status != "draft"
                or not EmploymentReviewHold.objects.filter(employee=employee, submission=target).exists()
                or EmploymentDecision.objects.filter(submission=target).exists()
                or draft.revisions.first().pk != target.revision_id):
            raise DraftConflict()
        outcome = Outcome.WITHDRAWN if withdraw else data["outcome"]
        if outcome == Outcome.APPROVED:
            recheck(employee, target.revision, request.user)
        decision = EmploymentDecision.objects.create(
            submission=target, actor=request.user, outcome=outcome, comment=data.get("comment", ""),
        )
        if outcome != Outcome.APPROVED:
            EmploymentReviewHold.objects.filter(submission=target).delete()
        bump(draft)
        if outcome == Outcome.APPROVED and target.revision.effective_from <= timezone.localdate():
            from .employment_application import apply_submission
            apply_submission(target.pk, source="approval")
        return Response(DecisionOutput(decision).data)
