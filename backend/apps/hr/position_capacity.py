"""Capacity authorizations and aggregate, non-binding staffing forecasts."""
from collections import Counter

from django.db import transaction
from django.db.models import F, OuterRef, Subquery
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.exceptions import APIException

from apps.accounts.models import User
from apps.organization.models import EmployeeProfile

from .employment_approvals import role_ids, valid_actor
from .models import EmploymentDecision, EmploymentRecord, EmploymentReviewHold, Position, PositionCapacity


class CapacityChange(serializers.Serializer):
    version = serializers.IntegerField(min_value=0, max_value=2147483646)
    authorized_headcount = serializers.IntegerField(min_value=0, max_value=2147483647, allow_null=True)
    reason = serializers.CharField(max_length=500, trim_whitespace=True)

    def to_internal_value(self, data):
        if not isinstance(data, dict) or set(data) - set(self.fields):
            raise serializers.ValidationError({"detail": "Unexpected capacity fields."})
        return super().to_internal_value(data)


class CapacityHistory(serializers.ModelSerializer):
    recorded_by_name = serializers.SerializerMethodField()

    def get_recorded_by_name(self, obj) -> str:
        actor = obj.recorded_by
        return " ".join(part.strip() for part in (actor.first_name, actor.last_name) if part and part.strip())

    class Meta:
        model = PositionCapacity
        fields = ("version", "authorized_headcount", "reason", "recorded_by", "recorded_by_name", "recorded_at")
        read_only_fields = fields


class CapacityConflict(APIException):
    status_code = 409
    default_detail = "Capacity has changed. Refresh the register before saving."


@transaction.atomic
def authorize(pk, actor, *, version, authorized_headcount, reason):
    position = get_object_or_404(Position.objects.select_for_update(), pk=pk)
    prior = position.capacity_revisions.first()
    if version != (prior.version if prior else 0):
        raise CapacityConflict()
    if authorized_headcount == (prior.authorized_headcount if prior else None):
        raise serializers.ValidationError({"authorized_headcount": "Enter a different capacity."})
    return PositionCapacity.objects.create(
        position=position, recorded_by=actor, reason=reason, version=version + 1,
        authorized_headcount=authorized_headcount,
    )


def balance(limit, occupied):
    return {
        "vacant": None if limit is None else max(limit - occupied, 0),
        "over_capacity": None if limit is None else max(occupied - limit, 0),
    }


def assignments(day):
    # Pick the effective record before considering status or position.
    last = EmploymentRecord.objects.filter(
        employee_id=OuterRef("employee_id"), effective_from__lte=day,
    ).order_by("-effective_from", "-pk").values("pk")[:1]
    rows = EmploymentRecord.objects.filter(pk=Subquery(last)).order_by().values_list(
        "employee_id", "pk", "status", "position_id",
    )
    return {employee: (pk, None if status == EmployeeProfile.EmploymentStatus.TERMINATED else position)
            for employee, pk, status, position in rows.iterator()}


def planned_moves(today, *, ids=None, through=None):
    holds = EmploymentReviewHold.objects.filter(
        submission__decision__outcome=EmploymentDecision.Outcome.APPROVED,
        submission__attempts__isnull=True,
        submission__revision__request__employee_id=F("employee_id"),
        submission__revision__request__status="draft",
        submission__revision__effective_from__gt=today,
        submission__decision__actor__is_active=True,
    )
    if ids is not None:
        holds = holds.filter(employee_id__in=ids)
    if through is not None:
        holds = holds.filter(submission__revision__effective_from__lte=through)
    rows = list(holds.values_list(
        "submission__decision__actor_id", "employee_id", "submission__revision__effective_from",
        "submission__revision__base_record_id", "submission__revision__comparison__after__position",
        "submission__decision__permission_review", "submission__decision__admin_override", "submission__route__role_id", "submission__approver_id",
        "submission__revision__request__requester_id", "employee__user_id",
    ))
    reviewers = User.objects.in_bulk({row[0] for row in rows})
    memberships = {}
    moves = []
    for pk, employee, day, base, target, shared, override, role, named, requester, subject in rows:
        actor = reviewers.get(pk)
        if not actor:
            continue
        if not shared and role and pk not in memberships:
            memberships[pk] = set(role_ids(actor).values_list("pk", flat=True))
        if valid_actor(actor, permission_review=shared, override=override, role_id=role, named=named, requester=requester,
                       subject=subject, memberships=memberships.get(pk)):
            moves.append((employee, day, base, target))
    return moves


def forecast(today, day):
    """Net employee moves between dates. Later recorded history supersedes a planned move."""
    current = assignments(today)
    future = assignments(day)
    active = set(Position.objects.filter(is_active=True).values_list("pk", flat=True))
    for employee, _, base, target in planned_moves(today, through=day):
        # A changed base also covers a subsequent transfer, correction or exit.
        if future.get(employee, (None, None))[0] == base and target in active:
            future[employee] = (base, target)

    incoming, outgoing = Counter(), Counter()
    for employee, (_, target) in future.items():
        source = current.get(employee, (None, None))[1]
        if source != target:
            if source:
                outgoing[source] += 1
            if target:
                incoming[target] += 1
    return incoming, outgoing, Counter(target for _, target in future.values() if target)
