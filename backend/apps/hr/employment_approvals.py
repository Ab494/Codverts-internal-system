"""Permission-based employment review. Apply due approvals and reserve future changes."""
from django.db import transaction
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

from apps.accounts.models import Role, RolePermission, User
from apps.accounts.permissions import has_code
from apps.organization.models import EmployeeProfile

from .documents import permitted_categories
from .employment_drafts import (
    CancelInput, DraftConflict, DraftProposal, RevisionOutput, review_state,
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


def role_ids(user):
    return user.roles.filter(grants__code="people.approve_employment_changes").order_by().values("pk")


def assigned_to(user, prefix=""):
    def match(**terms):
        return Q(**{prefix + key: value for key, value in terms.items()})

    # No access to drafts or unrelated closed revisions through the shared queue.
    independent = ~match(revision__request__requester=user) & ~match(revision__request__employee__user=user)
    pending = match(decision__isnull=True, pk__isnull=False) & independent
    reviewed = match(decision__actor=user) & ~match(decision__outcome="withdrawn")
    return pending | reviewed


def valid_actor(user, *, override, role_id, named, requester, subject, permission_review=False, memberships=None):
    if override:
        return user.is_active and user.is_superuser
    if user.pk in (requester, subject) or not eligible(user):
        return False
    if permission_review:
        return True
    if role_id is None:
        return named == user.pk
    if memberships is None:
        memberships = set(role_ids(user).values_list("pk", flat=True))
    return named is None and role_id in memberships


def eligible_roles():
    return Role.objects.filter(grants__code="people.approve_employment_changes").order_by("name")


class RouteOutput(serializers.ModelSerializer):
    class Meta:
        model = EmploymentApprovalRoute
        fields = ("id", "primary", "alternate", "role", "configured_by", "created_at")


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
    recent = EmploymentApprovalRoute.objects.select_related("primary", "alternate", "configured_by", "role")[:10]
    return {
        "roles": [{"id": role.pk, "label": role.name} for role in eligible_roles()],
        "history": [{
            "role": {"id": row.role_id, "label": row.role.name} if row.role_id else None,
            "id": row.pk, "primary": route_person(row.primary), "alternate": route_person(row.alternate),
            "configured_by": route_person(row.configured_by), "created_at": row.created_at,
        } for row in recent],
        "candidates": [route_person(user) for user in pool if eligible(user)],
    }


@method_decorator(never_cache, name="dispatch")
class EmploymentRouteView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]
    serializer_class = RouteOutput

    @extend_schema(responses={200: RouteOutput})
    def get(self, request):
        require(allowed(request.user, "manage_approval_flows"))
        if request.query_params.get("settings") == "1":
            return Response(route_settings())
        route = EmploymentApprovalRoute.objects.first()
        if not route:
            return Response(status=204)
        return Response(RouteOutput(route).data)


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
        fields = ("actor", "actor_label", "admin_override", "outcome", "comment", "decided_at", "application_status")

    actor_label = serializers.SerializerMethodField()

    def get_actor_label(self, obj) -> str:
        return route_person(obj.actor)["label"]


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
        return obj.pk in self.context["assigned"]

    def get_reviewer(self, obj) -> str:
        if obj.route_id is None:
            return "Open review"
        if obj.route.role_id:
            return "Role · " + obj.route.role.name
        return route_person(obj.approver)["label"]

    class Meta:
        model = EmploymentSubmission
        fields = ("number", "reviewer", "is_reviewer", "skipped_primary", "submitted_at", "decision")


class ReviewDetail(ReviewSummary):
    history = serializers.SerializerMethodField()
    can_override = serializers.SerializerMethodField()

    def get_can_override(self, obj) -> bool:
        user = self.context["request"].user
        return user.is_active and user.is_superuser and self.get_state(obj) == "pending"

    @extend_schema_field(ReviewEvent(many=True))
    def get_history(self, obj):
        # Repeat the viewer's scope for each submission. An older link cannot reveal later revisions.
        visible = self.context["view"].get_queryset().filter(
            revision__request_id=obj.revision.request_id, revision__number__lte=obj.revision.number,
        ).select_related("approver", "route__role", "decision__actor").order_by("-revision__number")
        user = self.context["request"].user
        assigned = set(visible.filter(assigned_to(user)).values_list("pk", flat=True)) if eligible(user) else set()
        return ReviewEvent(visible, many=True, context={**self.context, "assigned": assigned}).data

    revision = RevisionOutput(read_only=True)
    decision = DecisionOutput(read_only=True, allow_null=True)

    class Meta(ReviewSummary.Meta):
        fields = ReviewSummary.Meta.fields + ("decision", "history", "can_override")


class DecisionInput(CancelInput):
    outcome = serializers.ChoiceField(choices=[Outcome.APPROVED, Outcome.RETURNED, Outcome.REJECTED])
    comment = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if attrs["outcome"] in (Outcome.RETURNED, Outcome.REJECTED) and not attrs["comment"]:
            raise serializers.ValidationError({"comment": "Explain the decision."})
        return attrs


class OverrideInput(DecisionInput):
    comment = serializers.CharField(max_length=2000, allow_blank=False, trim_whitespace=True)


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
        submission = EmploymentSubmission.objects.create(revision=revision)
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
        return {"override": OverrideInput, "decide": DecisionInput, "withdraw": CancelInput, "retrieve": ReviewDetail}.get(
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
                scope |= assigned_to(user)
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

    @extend_schema(responses={200: DecisionOutput})
    @action(detail=True, methods=["post"])
    def override(self, request, pk=None):
        require(request.user.is_active and request.user.is_superuser)
        return self._finish(request, pk, withdraw=False, override=True)

    @transaction.atomic
    def _finish(self, request, pk, *, withdraw, override=False):
        form = self.get_serializer(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        rows = EmploymentSubmission.objects.select_related("route", "revision__request")
        if withdraw:
            rows = rows.filter(revision__request__requester=request.user)
        elif not override:
            # Authorize the candidate here and recheck fresh grants after acquiring locks.
            rows = rows.exclude(revision__request__requester=request.user).exclude(
                revision__request__employee__user=request.user,
            )
        target = get_object_or_404(rows, pk=pk)
        employee = EmployeeProfile.objects.select_for_update().get(pk=target.revision.request.employee_id)
        draft = EmploymentChangeRequest.objects.select_for_update().get(pk=target.revision.request_id)
        if not withdraw:
            actor = User.objects.get(pk=request.user.pk)
            require(valid_actor(actor, override=override, role_id=None, named=None, permission_review=True,
                                requester=draft.requester_id, subject=employee.user_id))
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
            admin_override=override, permission_review=not withdraw and not override,
        )
        if outcome != Outcome.APPROVED:
            EmploymentReviewHold.objects.filter(submission=target).delete()
        bump(draft)
        if outcome == Outcome.APPROVED and target.revision.effective_from <= timezone.localdate():
            from .employment_application import apply_submission
            apply_submission(target.pk, source="approval")
        return Response(DecisionOutput(decision).data)
