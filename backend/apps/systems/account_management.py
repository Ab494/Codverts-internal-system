from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, Throttled, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .account_management_models import (
    AdminResetAuthenticationLimit, AdminResetEvent, AdminResetRequest,
    DeploymentAccountDiscoveryState, DeploymentAccountGrant, ManagedDeploymentAccount,
)
from .models import Deployment


class RequestConflict(APIException):
    status_code = 409
    default_detail = "This request conflicts with an existing operation."


class PasswordConfirmation(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=1024)


class CreateResetRequest(PasswordConfirmation):
    account = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    reason = serializers.CharField(max_length=500)
    idempotency_key = serializers.UUIDField()


class Decision(PasswordConfirmation):
    status = serializers.ChoiceField(choices=[AdminResetRequest.Status.APPROVED, AdminResetRequest.Status.REJECTED])


class ResetEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdminResetEvent
        fields = ["id", "actor", "action", "created_at"]


class ResetRequestSerializer(serializers.ModelSerializer):
    deployment = serializers.IntegerField(source="account.deployment_id")
    account_name = serializers.CharField(source="account.display_name")
    events = ResetEventSerializer(many=True)

    class Meta:
        model = AdminResetRequest
        fields = ["id", "deployment", "account", "account_name", "requester", "status", "reason",
                  "created_at", "decided_by", "decided_at", "events"]


def confirm_password(user, password):
    now = timezone.now()
    window = timedelta(minutes=15)
    with transaction.atomic():
        throttle, _ = AdminResetAuthenticationLimit.objects.select_for_update().get_or_create(
            user=user, defaults={"window_started": now},
        )
        elapsed = now - throttle.window_started
        if elapsed >= window:
            throttle.window_started = now
            throttle.failures = 0
            elapsed = timedelta()
        if throttle.failures >= 5:
            raise Throttled(wait=(window - elapsed).total_seconds())
        active_user = get_user_model().objects.filter(pk=user.pk, is_active=True).first()
        confirmed = active_user is not None and active_user.check_password(password)
        throttle.failures = 0 if confirmed else throttle.failures + 1
        throttle.save(update_fields=["window_started", "failures"])
    if not confirmed:
        raise PermissionDenied("Could not confirm your current password.")


def require_grant(user, deployment_id, action_name):
    grant = DeploymentAccountGrant.objects.select_for_update().filter(
        user=user, deployment_id=deployment_id, **{f"can_{action_name}": True},
    ).first()
    if grant is None:
        raise PermissionDenied("You do not have permission for this deployment.")


def verify_target(account):
    if account.deployment.status != Deployment.Status.ACTIVE:
        raise ValidationError("The deployment is unavailable.")
    if not account.enabled or account.protected or not account.eligible_admin:
        raise ValidationError("This account is ineligible for administrator reset.")
    if not DeploymentAccountDiscoveryState.objects.filter(
        deployment=account.deployment, environment_url=account.deployment.environment_url,
    ).exists():
        raise ValidationError("The account is not linked to a verified connector installation.")
    if account.verified_at < timezone.now() - timedelta(hours=1):
        raise ValidationError("Refresh the account from its deployment before requesting or approving a reset.")


@method_decorator(never_cache, name="dispatch")
class AdminResetRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = ResetRequestSerializer
    lookup_value_regex = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"

    def get_queryset(self):
        grants = DeploymentAccountGrant.objects.filter(user=self.request.user)
        return AdminResetRequest.objects.select_related("account").prefetch_related("events").filter(
            Q(account__deployment_id__in=grants.filter(can_approve=True).values("deployment_id")) |
            Q(requester=self.request.user, account__deployment_id__in=grants.filter(can_request=True).values("deployment_id")),
        )

    def create(self, request):
        serializer = CreateResetRequest(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        account = get_object_or_404(
            ManagedDeploymentAccount.objects.filter(
                deployment_id__in=DeploymentAccountGrant.objects.filter(
                    user=request.user, can_request=True,
                ).values("deployment_id"),
            ),
            pk=values["account"],
        )
        confirm_password(request.user, values["current_password"])
        with transaction.atomic():
            account = ManagedDeploymentAccount.objects.select_for_update().get(pk=account.pk)
            require_grant(request.user, account.deployment_id, "request")
            existing = AdminResetRequest.objects.filter(requester=request.user, idempotency_key=values["idempotency_key"]).first()
            if existing is not None:
                if existing.account_id != account.pk or existing.reason != values["reason"]:
                    raise RequestConflict()
                return Response(self.get_serializer(existing).data)
            verify_target(account)
            reset, created = AdminResetRequest.objects.get_or_create(
                requester=request.user, idempotency_key=values["idempotency_key"],
                defaults={"account": account, "reason": values["reason"]},
            )
            if not created and (reset.account_id != account.pk or reset.reason != values["reason"]):
                raise RequestConflict()
            if created:
                AdminResetEvent.objects.create(request=reset, actor=request.user, action="requested")
        return Response(self.get_serializer(reset).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def decision(self, request, pk=None):
        serializer = Decision(data=request.data)
        serializer.is_valid(raise_exception=True)
        visible = self.get_object()
        if visible.requester_id == request.user.pk:
            raise PermissionDenied("A different administrator must approve or reject the request.")
        if not DeploymentAccountGrant.objects.filter(
            user=request.user, deployment_id=visible.account.deployment_id, can_approve=True,
        ).exists():
            raise PermissionDenied("You do not have permission to approve for this deployment.")
        confirm_password(request.user, serializer.validated_data["current_password"])
        with transaction.atomic():
            account = ManagedDeploymentAccount.objects.select_for_update().get(pk=visible.account_id)
            reset = AdminResetRequest.objects.select_for_update().get(pk=visible.pk)
            require_grant(request.user, account.deployment_id, "approve")
            target_status = serializer.validated_data["status"]
            if reset.status != AdminResetRequest.Status.AWAITING_APPROVAL:
                if reset.status == target_status and reset.decided_by_id == request.user.pk:
                    return Response(self.get_serializer(reset).data)
                raise RequestConflict("This request already has a decision.")
            if target_status == AdminResetRequest.Status.APPROVED:
                verify_target(account)
                if not DeploymentAccountGrant.objects.filter(
                    user_id=reset.requester_id, user__is_active=True, deployment_id=account.deployment_id, can_request=True,
                ).exists():
                    raise ValidationError("The requester no longer has access to this deployment.")
            reset.status = target_status
            reset.decided_by = request.user
            reset.decided_at = timezone.now()
            reset.save(update_fields=["status", "decided_by", "decided_at"])
            AdminResetEvent.objects.create(request=reset, actor=request.user, action=target_status)
        return Response(self.get_serializer(reset).data)
