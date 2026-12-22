"""Requester-only workspace. No operation here approves or applies employment changes."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from apps.organization.models import EmployeeProfile

from .documents import permitted_categories
from .employment_preview import (
    CanPreviewEmployment, EmploymentPreviewSerializer, EmploymentProposalSerializer, preview_employment,
)
from .position_lifecycle import lock_proposed_position
from .models import (
    EmployeeDocument, EmploymentChangeEvidence, EmploymentChangeRequest, EmploymentChangeRevision,
)


class DraftConflict(APIException):
    status_code = 409
    default_detail = "This draft changed or closed. Reload before continuing."


class StrictInput(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict) or set(data) - set(self.fields):
            raise serializers.ValidationError({"detail": "Unexpected request fields."})
        return super().to_internal_value(data)


class DraftProposal(EmploymentProposalSerializer):
    base_record_id = serializers.IntegerField(min_value=1, max_value=9223372036854775807)


class DraftInput(StrictInput):
    kind = serializers.ChoiceField(choices=EmploymentChangeRevision.Kind.choices)
    justification = serializers.CharField(max_length=2000)
    proposal = DraftProposal()
    document_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=9223372036854775807),
    )


class RevisionInput(DraftInput):
    version = serializers.IntegerField(min_value=1)


class CancelInput(StrictInput):
    version = serializers.IntegerField(min_value=1)


class RevisionOutput(serializers.ModelSerializer):
    document_ids = serializers.SerializerMethodField()

    class Meta:
        model = EmploymentChangeRevision
        fields = ("number", "kind", "justification", "effective_from", "proposal", "comparison",
                  "document_ids", "created_at")

    def get_document_ids(self, obj) -> list[int]:
        categories = permitted_categories(self.context["request"].user)
        return [link.document_id for link in obj.evidence.all()
                if link.document.employee_id == obj.request.employee_id and link.document.category in categories]


def review_state(revision):
    submission = getattr(revision, "submission", None)
    if submission is None:
        return "draft"
    decision = getattr(submission, "decision", None)
    return decision.outcome if decision else "pending"


class DraftSummary(serializers.ModelSerializer):
    workflow_status = serializers.SerializerMethodField()

    def get_workflow_status(self, obj) -> str:
        if obj.status == EmploymentChangeRequest.Status.CANCELLED:
            return obj.status
        return review_state(next(iter(obj.revisions.all()), None))

    class Meta:
        model = EmploymentChangeRequest
        fields = ("id", "reference", "employee", "requester", "status", "version", "created_at",
                  "updated_at", "cancelled_at", "workflow_status")


class DraftDetail(DraftSummary):
    revisions = RevisionOutput(many=True, read_only=True)

    class Meta(DraftSummary.Meta):
        fields = DraftSummary.Meta.fields + ("revisions",)


def append_revision(employee, actor, data, draft=None):
    proposal = data["proposal"]
    lock_proposed_position(proposal)
    result = preview_employment(employee, proposal)
    kind = EmploymentChangeRevision.Kind
    required = {
        kind.TRANSFER: "department", kind.PROMOTION: "position", kind.POSITION: "position",
        kind.SUPERVISOR: "supervisor", kind.TYPE: "employment_type",
    }
    if required[data["kind"]] not in result["changed_fields"]:
        raise serializers.ValidationError({"kind": "The proposal does not include the selected change."})

    ids = data["document_ids"]
    categories = permitted_categories(actor)
    documents = list(EmployeeDocument.objects.select_for_update().filter(
        employee=employee, pk__in=ids, category__in=categories,
    ).order_by("pk"))
    if len(documents) != len(ids):
        raise serializers.ValidationError({"document_ids": "Select distinct accessible documents for this employee."})

    if draft is None:
        draft = EmploymentChangeRequest.objects.create(employee=employee, requester=actor)
    else:
        draft.version += 1
        draft.save(update_fields=["version", "updated_at"])
    revision = EmploymentChangeRevision.objects.create(
        request=draft, number=draft.revisions.count() + 1, kind=data["kind"], justification=data["justification"],
        effective_from=proposal["effective_from"], base_record_id=result["base_record_id"],
        proposal={**proposal, "effective_from": proposal["effective_from"].isoformat()},
        comparison=dict(EmploymentPreviewSerializer(result).data),
    )
    EmploymentChangeEvidence.objects.bulk_create([
        EmploymentChangeEvidence(revision=revision, document=item) for item in documents
    ])
    return draft


@method_decorator(never_cache, name="dispatch")
class EmploymentDraftViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [CanPreviewEmployment]
    parser_classes = [JSONParser]
    filter_backends = []
    lookup_value_regex = "[0-9]+"
    queryset = EmploymentChangeRequest.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset
        rows = EmploymentChangeRequest.objects.filter(
            employee_id=self.kwargs["employee_id"], requester=self.request.user,
        )
        if self.action in ("list", "retrieve"):
            rows = rows.prefetch_related("revisions__submission__decision")
        if self.action == "retrieve":
            return rows.prefetch_related("revisions__evidence__document")
        return rows

    def get_serializer_class(self):
        return {"create": DraftInput, "update": RevisionInput, "cancel": CancelInput,
                "retrieve": DraftDetail}.get(self.action, DraftSummary)

    def locked_draft(self, version):
        draft = get_object_or_404(self.get_queryset().select_for_update(), pk=self.kwargs["pk"])
        if draft.status != EmploymentChangeRequest.Status.DRAFT or draft.version != version:
            raise DraftConflict()
        if review_state(draft.revisions.first()) not in ("draft", "returned", "withdrawn"):
            raise DraftConflict()
        return draft

    @extend_schema(responses={201: DraftSummary})
    @transaction.atomic
    def create(self, request, employee_id):
        payload = self.get_serializer(data=request.data)
        payload.is_valid(raise_exception=True)
        employee = get_object_or_404(EmployeeProfile.objects.select_for_update(), pk=employee_id)
        draft = append_revision(employee, request.user, payload.validated_data)
        return Response(DraftSummary(draft).data, status=201)

    @extend_schema(responses={200: DraftSummary})
    @transaction.atomic
    def update(self, request, employee_id, pk):
        payload = self.get_serializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        employee = get_object_or_404(EmployeeProfile.objects.select_for_update(), pk=employee_id)
        draft = self.locked_draft(data["version"])
        categories = permitted_categories(request.user)
        if draft.revisions.first().evidence.exclude(
            document__employee=employee, document__category__in=categories,
        ).exists():
            raise serializers.ValidationError("Access to all current supporting documents is required to revise this request.")
        append_revision(employee, request.user, data, draft)
        return Response(DraftSummary(draft).data)

    @extend_schema(responses={200: DraftSummary})
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def cancel(self, request, employee_id, pk):
        payload = self.get_serializer(data=request.data)
        payload.is_valid(raise_exception=True)
        draft = self.locked_draft(payload.validated_data["version"])
        draft.status = EmploymentChangeRequest.Status.CANCELLED
        draft.cancelled_at = timezone.now()
        draft.version += 1
        draft.save(update_fields=["status", "cancelled_at", "version", "updated_at"])
        return Response(DraftSummary(draft).data)
