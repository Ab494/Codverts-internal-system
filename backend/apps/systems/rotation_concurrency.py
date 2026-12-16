from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from rest_framework.exceptions import ValidationError

from .account_management_models import (
    AdminResetDispatch,
    AdminResetRequest,
    AlternativeRotationTarget,
    BulkRotationTarget,
    StaffAccessOperation,
)
from .models import Deployment


ACTIVE_ALTERNATIVE_STATES = (
    "queued",
    "checking",
    "needs_review",
)

ACTIVE_BULK_STATES = (
    "queued",
    "checking",
    "needs_review",
)

ACTIVE_RESET_STATES = (
    "",
    "direct_pending",
    "scheduled",
    "queued",
    "processing",
    "receipt_pending",
    "needs_review",
)


def lock_rotation_deployments(deployment_ids):
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError(
            "Rotation locks require an active transaction.",
        )

    ids = sorted(set(deployment_ids))

    deployments = list(
        Deployment.objects.select_for_update()
        .filter(pk__in=ids)
        .order_by("pk")
    )

    if len(deployments) != len(ids):
        raise ValidationError(
            "A selected deployment is unavailable.",
        )

    return {
        deployment.pk: deployment
        for deployment in deployments
    }


def ensure_no_alternative_rotation(deployment_ids):
    if AlternativeRotationTarget.objects.filter(
        deployment_id__in=deployment_ids,
        state__in=ACTIVE_ALTERNATIVE_STATES,
    ).exists():
        raise ValidationError(
            "An alternative administrator rotation is unresolved.",
        )


def ensure_no_legacy_rotation(deployment_ids):
    if AdminResetRequest.objects.filter(
        account__deployment_id__in=deployment_ids,
        status__in=["authorized", "approved"],
        decided_at__gte=timezone.now() - timedelta(hours=1),
        dispatch__isnull=True,
    ).exists():
        raise ValidationError(
            "An authorized administrator reset is awaiting dispatch.",
        )

    if AdminResetDispatch.objects.filter(
        request__account__deployment_id__in=deployment_ids,
        remote_status__in=ACTIVE_RESET_STATES,
    ).exists():
        raise ValidationError(
            "An administrator password change is unresolved.",
        )

    if BulkRotationTarget.objects.filter(
        account__deployment_id__in=deployment_ids,
        state__in=ACTIVE_BULK_STATES,
    ).exists():
        raise ValidationError(
            "A bulk administrator rotation is unresolved.",
        )


    if StaffAccessOperation.objects.filter(
        account__deployment_id__in=deployment_ids,
        outcome="pending",
    ).exists():
        raise ValidationError(
            "A staff-access change is unresolved.",
        )
