from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import CharField, Count, Exists, F, Max, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Cast
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, Throttled, ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.throttling import UserRateThrottle

from apps.accounts.permissions import FULL_ACCESS_ROLES, user_role_slugs
from apps.audit.models import AuditLog

from .account_discovery import DiscoveryError
from .account_management_models import (
    AdminResetAuthenticationLimit, AdminResetDispatch, AdminResetEvent, AdminResetRequest, BulkRotationRequest, BulkRotationTarget, ConnectionNotification,
    DeploymentAccountDiscoveryState, DeploymentAccountGrant, DeploymentConnectionCode, DeploymentConnectorCredentials, ManagedDeploymentAccount,
    StaffAccessOperation,
)
from .account_reset_config import configured_reset_deployments
from .account_reset_queue import StagingResetScope, enqueue_staging_reset
from .models import Deployment


class RequestConflict(APIException):
    status_code = 409
    default_detail = "This request conflicts with an existing operation."


class DirectResetUnavailable(APIException):
    status_code = 503
    default_detail = "In-app password reset is unavailable for this deployment."


class AccountEmailLookupThrottle(UserRateThrottle):
    scope = "account_email_lookup"
    rate = "60/minute"


class AccountEmailLookupSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)

    def validate_email(self, value):
        return value.strip().lower()


class PasswordConfirmation(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=1024)


class CreateAlternativeRotationRequest(PasswordConfirmation):
    email = serializers.EmailField(max_length=254)
    new_password = serializers.CharField(
        max_length=256,
        trim_whitespace=False,
        write_only=True,
    )
    reason = serializers.CharField(max_length=500)
    idempotency_key = serializers.UUIDField()


class CreateBulkRotationRequest(PasswordConfirmation):
    deployments = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=2**63 - 1), min_length=1, max_length=1000,
    )
    reason = serializers.CharField(max_length=500)
    idempotency_key = serializers.UUIDField()

    def validate_deployments(self, values):
        if len(values) != len(set(values)):
            raise serializers.ValidationError("Each deployment can be selected only once.")
        return sorted(values)


class CreateAlternativeBulkRotationRequest(CreateBulkRotationRequest):
    email = serializers.EmailField(max_length=254)

    def validate_deployments(self, values):
        values = super().validate_deployments(values)
        if len(values) > 100:
            raise serializers.ValidationError(
                "Select at most 100 deployments per operation.",
            )
        return values


class CreateResetRequest(PasswordConfirmation):
    account = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    reason = serializers.CharField(max_length=500)
    idempotency_key = serializers.UUIDField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=256, required=False)
    rotation_only = serializers.BooleanField(default=False)

    @sensitive_variables("value")
    def validate_new_password(self, value):
        try:
            value.encode("utf-8")
        except UnicodeError:
            raise serializers.ValidationError("Enter a valid password.") from None
        return value


class Decision(PasswordConfirmation):
    status = serializers.ChoiceField(choices=[AdminResetRequest.Status.APPROVED, AdminResetRequest.Status.REJECTED])


class ResetEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", default="")

    class Meta:
        model = AdminResetEvent
        fields = ["id", "actor", "actor_name", "action", "created_at"]


class ResetRequestSerializer(serializers.ModelSerializer):
    deployment = serializers.IntegerField(source="account.deployment_id")
    deployment_name = serializers.SerializerMethodField()
    environment_url = serializers.SerializerMethodField()
    account_name = serializers.CharField(source="account.display_name")
    requester_name = serializers.CharField(source="requester.full_name")
    events = ResetEventSerializer(many=True)
    remote_status = serializers.CharField(source="dispatch.remote_status", default="")

    class Meta:
        model = AdminResetRequest
        fields = ["id", "deployment", "deployment_name", "environment_url", "account", "account_name", "requester", "requester_name", "status", "reason",
                  "created_at", "decided_by", "decided_at", "remote_status", "events"]

    def get_deployment_name(self, reset):
        deployment = reset.account.deployment
        return (deployment.project or deployment.system or deployment.client).name

    def get_environment_url(self, reset):
        dispatch = getattr(reset, "dispatch", None)
        return dispatch.environment_url if dispatch else reset.account.deployment.environment_url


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


from .account_permissions import (
    has_account_permission,
    require_account_permission,
)


def has_full_account_access(user):
    return user.is_active and (user.is_superuser or bool(user_role_slugs(user) & FULL_ACCESS_ROLES))


def require_grant(user, deployment_id, action_name):
    if not user.is_active:
        raise PermissionDenied("You do not have permission for this deployment.")
    if has_full_account_access(user):
        return
    grant = DeploymentAccountGrant.objects.select_for_update().filter(
        user=user, deployment_id=deployment_id, **{f"can_{action_name}": True},
    ).first()
    if grant is None:
        raise PermissionDenied("You do not have permission for this deployment.")


def verify_target(account, *, check_connection=False):
    if account.deployment.status != Deployment.Status.ACTIVE:
        raise ValidationError("The deployment is unavailable.")
    if not account.enabled or account.protected or not account.eligible_admin:
        raise ValidationError("This account is ineligible for administrator reset.")
    if not DeploymentAccountDiscoveryState.objects.filter(
        deployment=account.deployment, environment_url=account.deployment.environment_url,
    ).exists():
        raise ValidationError("The account is not linked to a verified connector installation.")
    if check_connection and DeploymentConnectorCredentials.objects.filter(
        deployment_id=account.deployment_id, check_failed=True,
    ).exists():
        raise ValidationError("Refresh this deployment connection before changing its password.")
    if account.verified_at < timezone.now() - timedelta(hours=1):
        raise ValidationError("Refresh the account from its deployment before requesting or approving a reset.")


@method_decorator(never_cache, name="dispatch")
class AdminResetRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = ResetRequestSerializer
    lookup_value_regex = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"

    def get_queryset(self):
        grants = DeploymentAccountGrant.objects.filter(user=self.request.user)
        queryset = AdminResetRequest.objects.select_related(
            "account__deployment__project", "account__deployment__system",
            "account__deployment__client", "requester", "dispatch",
        ).prefetch_related(
            Prefetch("events", queryset=AdminResetEvent.objects.select_related("actor")),
        )
        if has_full_account_access(self.request.user):
            return queryset
        return queryset.filter(
            Q(account__deployment_id__in=grants.filter(can_approve=True).values("deployment_id")) |
            Q(requester=self.request.user, account__deployment_id__in=grants.filter(can_request=True).values("deployment_id")),
        )

    def filter_queryset(self, queryset):
        if self.action != "list":
            return queryset
        filters = ResetRequestFilters(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        values = filters.validated_data
        if "deployment" in values:
            queryset = queryset.filter(account__deployment_id=values["deployment"])
        if "status" in values:
            queryset = queryset.filter(status=values["status"])
        if "outcome" in values:
            queryset = queryset.filter(dispatch__remote_status=values["outcome"])
        if search := values.get("search"):
            queryset = queryset.filter(
                Q(account__display_name__icontains=search) | Q(dispatch__environment_url__icontains=search)
                | Q(account__deployment__environment_url__icontains=search)
                | Q(account__deployment__project__name__icontains=search)
                | Q(account__deployment__system__name__icontains=search)
                | Q(account__deployment__client__name__icontains=search)
            )
        return queryset

    @sensitive_variables("request", "serializer", "values", "password")
    def create(self, request):
        require_account_permission(request.user, "rotate_password")
        from .account_reset_dispatch import apply_direct_reset, direct_reset_client
        from .rotation_concurrency import (
            lock_rotation_deployments,
            ensure_no_alternative_rotation,
        )

        serializer = CreateResetRequest(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        account = get_object_or_404(
            ManagedDeploymentAccount.objects.filter(
                deployment_id__in=operator_deployments(request.user).filter(can_request=True).values("pk"),
            ),
            pk=values["account"],
        )
        confirm_password(request.user, values["current_password"])
        password = values.get("new_password")
        dispatch = None
        with transaction.atomic():
            lock_rotation_deployments([account.deployment_id])
            account = ManagedDeploymentAccount.objects.select_for_update().get(pk=account.pk)
            require_grant(request.user, account.deployment_id, "request")
            if values["rotation_only"] and (password is None or not account.is_rotation_account):
                raise ValidationError("The account is no longer verified as the shared super-admin.")
            existing = AdminResetRequest.objects.filter(requester=request.user, idempotency_key=values["idempotency_key"]).first()
            if existing is not None:
                if (existing.account_id != account.pk or existing.reason != values["reason"]
                        or existing.events.filter(action="direct_pending").exists() != (password is not None)):
                    raise RequestConflict()
                return Response(self.get_serializer(existing).data)
            ensure_no_alternative_rotation([account.deployment_id])
            verify_target(account, check_connection=True)
            if BulkRotationTarget.objects.filter(
                account=account, state__in=["queued", "checking", "needs_review"],
            ).exists():
                raise ValidationError("This account already has a bulk password change in progress or needs review.")
            if password is not None:
                try:
                    client = direct_reset_client(account.deployment)
                except DiscoveryError:
                    raise DirectResetUnavailable() from None
                if client is None:
                    raise DirectResetUnavailable()
            reset, created = AdminResetRequest.objects.get_or_create(
                requester=request.user, idempotency_key=values["idempotency_key"],
                defaults={
                    "account": account, "reason": values["reason"],
                    "status": AdminResetRequest.Status.AUTHORIZED,
                    "decided_by": request.user, "decided_at": timezone.now(),
                },
            )
            if not created and (reset.account_id != account.pk or reset.reason != values["reason"]):
                raise RequestConflict()
            if created:
                AdminResetEvent.objects.create(request=reset, actor=request.user, action="authorized")
                direct_scope = None if password is None else StagingResetScope(
                    str(account.deployment_id), account.deployment.environment_url, client.installation,
                )
                dispatch = enqueue_staging_reset(reset, account, direct_scope=direct_scope)
                if password is not None and dispatch is None:
                    raise DirectResetUnavailable()

                if password is not None and dispatch is not None:
                    from .shared_rotation_secrets import encrypt_dispatch_password

                    dispatch.encrypted_password = encrypt_dispatch_password(
                        dispatch, password,
                    )
                    dispatch.save(update_fields=["encrypted_password"])

        if password is not None and dispatch is not None:
            apply_direct_reset(dispatch, client, password)
            reset.refresh_from_db()
        return Response(self.get_serializer(reset).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def decision(self, request, pk=None):
        require_account_permission(request.user, "approve_rotation")
        from .rotation_concurrency import (
            lock_rotation_deployments,
            ensure_no_alternative_rotation,
        )

        serializer = Decision(data=request.data)
        serializer.is_valid(raise_exception=True)
        visible = self.get_object()
        if visible.requester_id == request.user.pk:
            raise PermissionDenied("A different administrator must approve or reject the request.")
        if not operator_deployments(request.user).filter(pk=visible.account.deployment_id, can_approve=True).exists():
            raise PermissionDenied("You do not have permission to approve for this deployment.")
        confirm_password(request.user, serializer.validated_data["current_password"])
        with transaction.atomic():
            lock_rotation_deployments([visible.account.deployment_id])
            account = ManagedDeploymentAccount.objects.select_for_update().get(pk=visible.account_id)
            reset = AdminResetRequest.objects.select_for_update().get(pk=visible.pk)
            require_grant(request.user, account.deployment_id, "approve")
            target_status = serializer.validated_data["status"]
            if reset.status != AdminResetRequest.Status.AWAITING_APPROVAL:
                if reset.status == target_status and reset.decided_by_id == request.user.pk:
                    return Response(self.get_serializer(reset).data)
                raise RequestConflict("This request already has a decision.")
            if target_status == AdminResetRequest.Status.APPROVED:
                ensure_no_alternative_rotation([account.deployment_id])
                verify_target(account)
                if not reset.requester.is_active or not operator_deployments(reset.requester).filter(
                    pk=account.deployment_id, can_request=True,
                ).exists():
                    raise ValidationError("The requester no longer has access to this deployment.")
            reset.status = target_status
            reset.decided_by = request.user
            reset.decided_at = timezone.now()
            reset.save(update_fields=["status", "decided_by", "decided_at"])
            AdminResetEvent.objects.create(request=reset, actor=request.user, action=target_status)
            if target_status == AdminResetRequest.Status.APPROVED:
                enqueue_staging_reset(reset, account)
        return Response(self.get_serializer(reset).data)


class ManagedAccountSerializer(serializers.ModelSerializer):
    readiness = serializers.SerializerMethodField()
    can_manage_access = serializers.SerializerMethodField()
    pending_access_enabled = serializers.SerializerMethodField()

    class Meta:
        model = ManagedDeploymentAccount
        fields = ["id", "display_name", "remote_id", "verified_at", "readiness", "enabled",
                  "can_manage_access", "pending_access_enabled"]

    def get_can_manage_access(self, account):
        return (
            self.context.get("manage_access", False) and (
                getattr(account, "pending_access", None) is not None
                or (account.can_manage_staff_access and not account.protected and not account.is_rotation_account
                    and account.verified_at >= self.context["stale_before"])
            )
        )

    def get_pending_access_enabled(self, account):
        return getattr(account, "pending_access", None) if self.context.get("manage_access", False) else None

    def get_readiness(self, account):
        if account.protected:
            return "protected"
        if not account.enabled:
            return "unavailable"
        if not account.eligible_admin:
            return "not_eligible"
        if account.verified_at < self.context["stale_before"]:
            return "stale"
        return "ready" if self.context.get("reset_configured", True) else "not_configured"


class ResetRequestFilters(serializers.Serializer):
    deployment = serializers.IntegerField(min_value=1, max_value=2**63 - 1, required=False)
    status = serializers.ChoiceField(choices=AdminResetRequest.Status.choices, required=False)
    search = serializers.CharField(max_length=150, allow_blank=True, required=False)
    outcome = serializers.ChoiceField(choices=[
        "password_changed", "direct_pending", "needs_review", "password_rejected",
        "blocked", "target_ineligible", "expired", "link_sent",
    ], required=False)


class AccountSearch(serializers.Serializer):
    search = serializers.CharField(max_length=150, allow_blank=True, required=False)


class DeploymentSearch(AccountSearch):
    shared_admin = serializers.BooleanField(default=False)
    needs_attention = serializers.BooleanField(default=False)


class ConnectorCredentials(serializers.Serializer):
    installation = serializers.CharField(max_length=80)
    mount = serializers.CharField(max_length=120, default="/connect")
    key_id = serializers.CharField(max_length=80)
    secret = serializers.RegexField(r"\A[0-9a-f]{64}\Z", write_only=True)
    reset_key_id = serializers.CharField(max_length=80, required=False)
    reset_secret = serializers.RegexField(r"\A[0-9a-f]{64}\Z", write_only=True, required=False)

    def validate(self, attrs):
        if bool(attrs.get("reset_key_id")) != bool(attrs.get("reset_secret")):
            raise serializers.ValidationError("Enter both the reset key ID and reset secret to verify password resets.")
        return attrs


class ConnectorEnrollment(ConnectorCredentials, PasswordConfirmation):
    check_only = serializers.BooleanField()


class InstallerTokenRequest(PasswordConfirmation):
    allow_password_changes = serializers.BooleanField(default=False)


class ConnectorRegistration(ConnectorCredentials):
    token = serializers.RegexField(r"\Acops_install_[A-Za-z0-9_-]{43}\Z", write_only=True)


class RedeemConnectionCode(PasswordConfirmation):
    code = serializers.RegexField(r"\Acops_[A-Za-z0-9_-]{43}\Z", write_only=True)


class StaffAccessChange(PasswordConfirmation):
    account = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    operation_id = serializers.UUIDField()
    enabled = serializers.BooleanField()
    reason = serializers.CharField(max_length=500, default="")


class StaffAccessHistoryFilter(AccountSearch):
    outcome = serializers.ChoiceField(choices=[
        "pending", "access_suspended", "access_restored", "suspend_ineligible",
        "restore_ineligible", "access_rejected",
    ], required=False)


class StaffAccessHistorySerializer(serializers.ModelSerializer):
    deployment_name = serializers.SerializerMethodField()
    account_name = serializers.CharField(source="account.display_name")
    requester_name = serializers.CharField(source="actor.full_name")
    requester = serializers.IntegerField(source="actor_id")
    completed_at = serializers.DateTimeField()

    class Meta:
        model = StaffAccessOperation
        fields = ["id", "deployment_name", "environment_url", "account_name", "requester_name", "requester",
                  "enabled", "reason", "outcome", "created_at", "completed_at"]

    def get_deployment_name(self, operation):
        deployment = operation.account.deployment
        return (deployment.project or deployment.system or deployment.client).name


def operator_deployments(user):
    deployments = Deployment.objects.all()
    if not user.is_active:
        return deployments.none().annotate(can_request=Value(False), can_approve=Value(False))
    if has_full_account_access(user):
        return deployments.annotate(can_request=Value(True), can_approve=Value(True))
    grants = DeploymentAccountGrant.objects.filter(user=user, deployment_id=OuterRef("pk"))
    return deployments.annotate(
        can_request=Exists(grants.filter(can_request=True)),
        can_approve=Exists(grants.filter(can_approve=True)),
    ).filter(Q(can_request=True) | Q(can_approve=True))


def bulk_outcome_times(job_ids):
    return dict(AuditLog.objects.filter(
        model_label="systems.BulkRotationTarget", object_id__in=job_ids, changes__has_key="outcome",
    ).order_by().values("object_id").annotate(last_outcome=Max("created_at")).values_list("object_id", "last_outcome"))


def shared_rotation_details(deployments, cutoff):
    from .account_reset_dispatch import direct_reset_client

    accounts = {}
    for account in ManagedDeploymentAccount.objects.filter(
        deployment_id__in=[deployment.pk for deployment in deployments], is_rotation_account=True,
    ):
        accounts[account.deployment_id] = None if account.deployment_id in accounts else account
    successful_changes = {
        row["request__account_id"]: row["last_change"]
        for row in AdminResetEvent.objects.filter(
            action="password_changed",
            request__account_id__in=[account.pk for account in accounts.values() if account],
            request__dispatch__environment_url=F("request__account__deployment__environment_url"),
            request__dispatch__installation_id=F("request__account__deployment__deploymentaccountdiscoverystate__installation_id"),
        ).order_by().values("request__account_id").annotate(last_change=Max("created_at"))
    }
    bulk_jobs = dict(BulkRotationTarget.objects.filter(
        state=BulkRotationTarget.State.CHANGED,
        account_id__in=[account.pk for account in accounts.values() if account],
        origin=F("account__deployment__environment_url"),
        installation=F("account__deployment__deploymentaccountdiscoverystate__installation_id"),
    ).annotate(audit_id=Cast("pk", output_field=CharField())).values_list("audit_id", "account_id"))
    for audit_id, changed_at in bulk_outcome_times(bulk_jobs).items():
        account_id = bulk_jobs[audit_id]
        previous = successful_changes.get(account_id)
        if previous is None or changed_at > previous:
            successful_changes[account_id] = changed_at

    try:
        targets = configured_reset_deployments()
    except DiscoveryError:
        targets = {}

    result = {}
    for deployment in deployments:
        binding = getattr(deployment, "deploymentaccountdiscoverystate", None)
        account = accounts.get(deployment.pk) if binding and binding.environment_url == deployment.environment_url else None
        account_data = ManagedAccountSerializer(account, context={"stale_before": cutoff}).data if account else None
        status = account_data["readiness"] if account_data else "unverified"
        if deployment.status != Deployment.Status.ACTIVE:
            status = "unavailable"
        elif status == "ready" and getattr(deployment, "deploymentconnectorcredentials", None) and deployment.deploymentconnectorcredentials.check_failed:
            status = "stale"
        elif status == "ready" and not deployment.can_request:
            status = "permission_required"
        elif status == "ready":
            if deployment.has_saved_connector or targets is None:
                try:
                    client = direct_reset_client(deployment)
                except DiscoveryError:
                    client = None
                configured = client is not None and client.installation == binding.installation_id
            else:
                target = targets.get(deployment.pk)
                configured = target is not None and target.scope.matches(
                    deployment.pk, deployment.environment_url, binding.installation_id,
                )
            if not configured:
                status = "not_configured"
        result[deployment.pk] = {
            "account": account_data, "status": status,
            "last_password_change": successful_changes.get(account.pk) if account else None,
        }
    return result


@method_decorator(never_cache, name="dispatch")
class AccountManagementViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    lookup_value_regex = r"[0-9]+"

    def connection_alerts_for(self, user):
        if not has_full_account_access(user):
            raise PermissionDenied("Only platform administrators can view connection alerts.")
        return ConnectionNotification.objects.filter(user=user)

    @action(detail=False, url_path="connection-notifications")
    def connection_notifications(self, request):
        require_account_permission(request.user, "access")
        notifications = self.connection_alerts_for(request.user)
        page = self.paginate_queryset(notifications.order_by("-created_at", "-pk"))
        return self.get_paginated_response([{
            "id": item.pk, "message": item.message, "failed": item.failed,
            "created_at": item.created_at, "is_read": item.read_at is not None,
        } for item in page])

    @action(detail=False, url_path="connection-notifications/unread-count")
    def connection_notification_count(self, request):
        require_account_permission(request.user, "access")
        return Response({"count": self.connection_alerts_for(request.user).filter(read_at__isnull=True).count()})

    @action(detail=False, methods=["post"], url_path=r"connection-notifications/(?P<notification_id>[0-9]{1,19})/read")
    def read_connection_notification(self, request, notification_id=None):
        require_account_permission(request.user, "access")
        if int(notification_id) > 2**63 - 1:
            raise ValidationError("Invalid notification ID.")
        item = get_object_or_404(self.connection_alerts_for(request.user), pk=notification_id)
        ConnectionNotification.objects.filter(pk=item.pk, read_at__isnull=True).update(read_at=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["post"], url_path="connection-notifications/mark-all-read")
    def read_all_connection_notifications(self, request):
        require_account_permission(request.user, "access")
        self.connection_alerts_for(request.user).filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, url_path="staff-access-history")
    def staff_access_history(self, request):
        require_account_permission(request.user, "view_history")
        if not has_full_account_access(request.user):
            raise PermissionDenied("Only platform administrators can view staff access history.")
        filters = StaffAccessHistoryFilter(data=request.query_params)
        filters.is_valid(raise_exception=True)
        values = filters.validated_data
        completed = AuditLog.objects.filter(
            model_label="systems.StaffAccessOperation", object_id=Cast(OuterRef("pk"), CharField()),
            action=AuditLog.Action.UPDATE,
        ).order_by("-created_at").values("created_at")[:1]
        operations = StaffAccessOperation.objects.select_related(
            "account__deployment__project", "account__deployment__system", "account__deployment__client", "actor",
        ).annotate(completed_at=Subquery(completed)).order_by("-created_at", "-pk")
        if outcome := values.get("outcome"):
            operations = operations.filter(outcome=outcome)
        if search := values.get("search"):
            operations = operations.filter(
                Q(account__display_name__icontains=search) | Q(environment_url__icontains=search)
                | Q(account__deployment__project__name__icontains=search)
                | Q(account__deployment__system__name__icontains=search)
                | Q(account__deployment__client__name__icontains=search)
            )
        page = self.paginate_queryset(operations)
        return self.get_paginated_response(StaffAccessHistorySerializer(page, many=True).data)

    @action(detail=False)
    def context(self, request):
        user = request.user
        full_access = has_full_account_access(user)
        has_access = has_account_permission(user, "access") and (
            full_access or operator_deployments(user).exists()
        )
        return Response({
            "has_access": has_access,
            "can_manage_connectors": (
                full_access and has_account_permission(user, "manage_connections")
            ),
            "can_view_password_vault": (
                full_access and has_account_permission(user, "view_vault")
            ),
        })

    @action(detail=False)
    def overview(self, request):
        require_account_permission(request.user, "access")
        deployments = operator_deployments(request.user)
        fresh = Q(
            status=Deployment.Status.ACTIVE,
            deploymentaccountdiscoverystate__environment_url=F("environment_url"),
            deploymentaccountdiscoverystate__last_started_at__gte=timezone.now() - timedelta(hours=1),
        )
        counts = deployments.aggregate(total=Count("pk"), verified=Count("pk", filter=fresh))
        return Response({**counts, "needs_verification": counts["total"] - counts["verified"]})

    def list(self, request):
        require_account_permission(request.user, "access")
        serializer = DeploymentSearch(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        deployments = operator_deployments(request.user).select_related(
            "project", "system", "client", "deploymentaccountdiscoverystate", "deploymentconnectorcredentials",
        ).annotate(has_saved_connector=Exists(
            DeploymentConnectorCredentials.objects.filter(deployment_id=OuterRef("pk")),
        )).order_by("client__name", "pk")
        search = serializer.validated_data.get("search")
        if search:
            deployments = deployments.filter(
                Q(project__name__icontains=search) | Q(system__name__icontains=search) |
                Q(client__name__icontains=search) | Q(environment_url__icontains=search),
            )
        cutoff = timezone.now() - timedelta(hours=1)
        can_manage_connector = has_full_account_access(request.user)
        if serializer.validated_data["needs_attention"]:
            if not can_manage_connector:
                raise PermissionDenied("Only platform administrators can filter connections needing attention.")
            fresh = Q(
                deploymentaccountdiscoverystate__environment_url=F("environment_url"),
                deploymentaccountdiscoverystate__last_started_at__gte=cutoff,
            )
            deployments = deployments.filter(status=Deployment.Status.ACTIVE).filter(
                Q(deploymentconnectorcredentials__check_failed=True) | ~fresh,
            )
        page = self.paginate_queryset(deployments)
        rotations = shared_rotation_details(page, cutoff) if serializer.validated_data["shared_admin"] else {}
        results = []
        for deployment in page:
            binding = getattr(deployment, "deploymentaccountdiscoverystate", None)
            last_verified = binding.last_started_at if binding and binding.environment_url == deployment.environment_url else None
            if deployment.status != Deployment.Status.ACTIVE:
                state = "unavailable"
            elif last_verified is None:
                state = "unverified"
            else:
                state = "verified" if last_verified >= cutoff else "stale"
            saved_connection = getattr(deployment, "deploymentconnectorcredentials", None)
            connection = saved_connection if can_manage_connector else None
            results.append({
                "id": deployment.pk,
                "name": deployment.project.name if deployment.project else deployment.system.name if deployment.system else deployment.client.name,
                "client": deployment.client.name, "environment_url": deployment.environment_url,
                "environment": deployment.environment,
                "verification": state, "last_verified_at": last_verified,
                "can_request": deployment.can_request, "can_approve": deployment.can_approve,
                "can_enroll": can_manage_connector and deployment.status == Deployment.Status.ACTIVE and bool(deployment.environment_url),
                "installation_id": binding.installation_id if can_manage_connector and last_verified else None,
                "has_saved_connector": bool(connection and connection.encrypted_credentials),
                "can_check_connection": bool(
                    deployment.can_request and deployment.status == Deployment.Status.ACTIVE
                    and saved_connection and saved_connection.encrypted_credentials
                ),
                "connection_revoked": bool(connection and not connection.encrypted_credentials),
                "last_connection_check": connection.last_checked_at if connection else None,
                "connection_check_failed": bool(connection and connection.check_failed),
                "shared_admin": rotations.get(deployment.pk),
            })
        return self.get_paginated_response(results)

    @action(detail=False, methods=["get", "post"], url_path="bulk-rotation-requests")
    @sensitive_variables("request", "serializer", "values")
    def bulk_rotation_requests(self, request):
        require_account_permission(
            request.user,
            "view_history" if request.method == "GET" else "bulk_rotate",
        )
        from .bulk_rotation import queue_targets

        if request.method == "GET":
            requests = BulkRotationRequest.objects.filter(
                requester=request.user,
                alternative_jobs__isnull=True,
            ).order_by("-created_at", "-pk")
            page = self.paginate_queryset(requests)
            return self.get_paginated_response([
                {"id": item.pk, "reason": item.reason, "created_at": item.created_at} for item in page
            ])

        serializer = CreateBulkRotationRequest(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        confirm_password(request.user, values["current_password"])
        ids = values["deployments"]
        deployments = list(operator_deployments(request.user).filter(
            pk__in=ids, can_request=True,
        ).select_related("deploymentaccountdiscoverystate", "deploymentconnectorcredentials").annotate(has_saved_connector=Exists(
            DeploymentConnectorCredentials.objects.filter(deployment_id=OuterRef("pk")),
        )).order_by("pk"))
        if len(deployments) != len(ids):
            raise PermissionDenied("You do not have reset permission for every selected deployment.")

        key = values["idempotency_key"]
        reason = values["reason"]
        operation = BulkRotationRequest.objects.filter(requester=request.user, idempotency_key=key).first()
        created = False
        if operation is None:
            details = shared_rotation_details(deployments, timezone.now() - timedelta(hours=1))
            unavailable = [
                {"deployment": deployment.pk, "status": details[deployment.pk]["status"]}
                for deployment in deployments if details[deployment.pk]["status"] != "ready"
            ]
            if unavailable:
                return Response(
                    {"detail": "Some selected deployments are no longer ready.", "unavailable": unavailable},
                    status=status.HTTP_409_CONFLICT,
                )
            targets = [{
                "deployment": deployment.pk,
                "account": details[deployment.pk]["account"]["id"],
                "environment": deployment.environment,
                "origin": deployment.environment_url,
                "installation": deployment.deploymentaccountdiscoverystate.installation_id,
            } for deployment in deployments]
            try:
                with transaction.atomic():
                    operation, created = BulkRotationRequest.objects.get_or_create(
                        requester=request.user, idempotency_key=key,
                        defaults={"reason": reason, "targets": targets, "requires_approval": False},
                    )
                    if created:
                        queue_targets(operation)
                        AuditLog.objects.create(
                            actor=request.user, action=AuditLog.Action.CREATE,
                            model_label="systems.BulkRotationRequest", object_id=str(operation.pk),
                            object_repr="Bulk password rotation request",
                            changes={"deployment_ids": ids, "requires_approval": False},
                        )
            except IntegrityError as error:
                if getattr(getattr(error.__cause__, "diag", None), "constraint_name", None) != "systems_unique_active_bulk_target":
                    raise
                raise ValidationError({"detail": "A selected account already has a rotation in progress or needs review."}) from None
        if (
            operation.reason != reason
            or [target["deployment"] for target in operation.targets] != ids
            or any(
                target.get("mode") == "alternative"
                for target in operation.targets
            )
        ):
            raise RequestConflict()
        return Response(
            {"id": operation.pk, "target_count": len(operation.targets), "requires_approval": False},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=False, url_path=r"bulk-rotation-requests/(?P<operation_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")
    def bulk_rotation_detail(self, request, operation_id=None):
        require_account_permission(request.user, "view_history")
        lookup = serializers.UUIDField().run_validation(operation_id)
        operation = get_object_or_404(
            BulkRotationRequest,
            pk=lookup,
            requester=request.user,
            alternative_jobs__isnull=True,
        )
        deployments = operator_deployments(request.user).filter(can_request=True).values("pk")
        jobs = list(operation.jobs.filter(account__deployment_id__in=deployments).select_related(
            "account__deployment__system", "account__deployment__project", "account__deployment__client",
        ).order_by("account__deployment_id"))
        outcome_times = bulk_outcome_times([str(job.pk) for job in jobs])
        environments = {target["deployment"]: target["environment"] for target in operation.targets}
        return Response({
            "id": operation.pk,
            "reason": operation.reason,
            "operator": operation.requester.full_name,
            "created_at": operation.created_at,
            "results": [{
                "id": job.pk, "state": job.state, "origin": job.origin,
                "environment": environments.get(job.account.deployment_id, ""),
                "completed_at": outcome_times.get(str(job.pk)),
                "session_verification": "not_measured" if job.state == BulkRotationTarget.State.CHANGED else "not_applicable",
                "name": (job.account.deployment.project or job.account.deployment.system or job.account.deployment.client).name,
            } for job in jobs],
        })

    @action(detail=False, methods=["post"], url_path=r"bulk-rotation-result/(?P<target_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/check")
    @sensitive_variables()
    def check_bulk_rotation_result(self, request, target_id=None):
        require_account_permission(request.user, "bulk_rotate")
        from .bulk_rotation import reconcile_uncertain_target

        serializer = PasswordConfirmation(data=request.data)
        serializer.is_valid(raise_exception=True)
        confirm_password(request.user, serializer.validated_data["current_password"])
        deployment_ids = operator_deployments(request.user).filter(can_request=True).values("pk")
        target = get_object_or_404(
            BulkRotationTarget.objects.select_related("account__deployment", "operation"),
            pk=target_id, operation__requester=request.user, account__deployment_id__in=deployment_ids,
        )
        state = target.state
        if state == BulkRotationTarget.State.UNCERTAIN:
            state = reconcile_uncertain_target(target)
            AuditLog.objects.create(
                actor=request.user, action=AuditLog.Action.UPDATE,
                model_label="systems.BulkRotationTarget", object_id=str(target.pk),
                object_repr="Bulk rotation receipt checked",
                changes={"operation_id": str(target.operation_id), "deployment_id": target.account.deployment_id, "state": state},
            )
        return Response({"state": state})

    @action(detail=False, methods=["post"], url_path=r"bulk-rotation-result/(?P<target_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/retry")
    @sensitive_variables()
    def retry_bulk_rotation_result(self, request, target_id=None):
        require_account_permission(request.user, "bulk_rotate")
        from .bulk_rotation import queue_targets, receipt_client
        from .rotation_concurrency import lock_rotation_deployments

        serializer = PasswordConfirmation(data=request.data)
        serializer.is_valid(raise_exception=True)
        confirm_password(request.user, serializer.validated_data["current_password"])
        target = get_object_or_404(
            BulkRotationTarget.objects.select_related("operation"),
            pk=target_id, operation__requester=request.user,
        )
        key = uuid5(NAMESPACE_URL, f"codverts:bulk-rotation-retry:{target.pk}")
        with transaction.atomic():
            lock_rotation_deployments([target.account.deployment_id])
            account = ManagedDeploymentAccount.objects.select_for_update().get(pk=target.account_id)
            require_grant(request.user, account.deployment_id, "request")
            existing = BulkRotationRequest.objects.filter(requester=request.user, idempotency_key=key).first()
            if existing:
                return Response({"id": existing.pk})
            if target.state not in {BulkRotationTarget.State.FAILED, BulkRotationTarget.State.UNAVAILABLE}:
                raise ValidationError("Only failed or unavailable rotations can be retried.")
            if BulkRotationTarget.objects.filter(
                account=account, operation__created_at__gt=target.operation.created_at,
            ).exists() or AdminResetRequest.objects.filter(
                account=account, created_at__gt=target.operation.created_at,
            ).exists():
                raise ValidationError("This account has a newer password change request. Open its latest result.")
            verify_target(account, check_connection=True)
            if not account.is_rotation_account:
                raise ValidationError("This account is no longer verified as the shared super-admin.")
            if not DeploymentAccountDiscoveryState.objects.filter(
                deployment_id=account.deployment_id, installation_id=target.installation,
                environment_url=target.origin,
            ).exists():
                raise ValidationError("The deployment connection has changed. Review the current deployment first.")
            try:
                receipt_client(target)
            except DiscoveryError:
                raise DirectResetUnavailable() from None
            deployment = account.deployment
            retry = BulkRotationRequest.objects.create(
                requester=request.user, idempotency_key=key, reason=target.operation.reason,
                targets=[{
                    "deployment": deployment.pk, "account": account.pk, "environment": deployment.environment,
                    "origin": target.origin, "installation": target.installation,
                }], requires_approval=False,
            )
            queue_targets(retry)
            AuditLog.objects.create(
                actor=request.user, action=AuditLog.Action.CREATE,
                model_label="systems.BulkRotationRequest", object_id=str(retry.pk),
                object_repr="Bulk password rotation retried",
                changes={"original_target": str(target.pk), "deployment_ids": [deployment.pk]},
            )
        return Response({"id": retry.pk}, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path=r"bulk-rotation-password/(?P<target_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")
    @sensitive_variables()
    def bulk_rotation_password(self, request, target_id=None):
        require_account_permission(request.user, "reveal_passwords")

        response = Response(
            {"detail": "Retrieve credentials through the Password Vault."},
            status=status.HTTP_410_GONE,
        )
        response["Cache-Control"] = "no-store"
        return response

    @action(detail=True, url_path="connection-summary")
    @sensitive_variables()
    def connection_summary(self, request, pk=None):
        require_account_permission(request.user, "manage_connections")
        from .account_connector_credentials import saved_connector_credentials

        if not has_full_account_access(request.user):
            raise PermissionDenied("Only platform administrators can view connection settings.")
        deployment = get_object_or_404(Deployment, pk=pk)
        saved = getattr(deployment, "deploymentconnectorcredentials", None)
        binding = getattr(deployment, "deploymentaccountdiscoverystate", None)
        verified_at = (
            binding.last_started_at if binding and binding.environment_url == deployment.environment_url else None
        )
        reset_enabled = None
        if not saved or not saved.encrypted_credentials:
            state = "disconnected"
        else:
            try:
                credentials = saved_connector_credentials(deployment)
            except DiscoveryError:
                state = "needs_attention"
            else:
                reset_enabled = bool(credentials["reset_key_id"])
                if deployment.status != Deployment.Status.ACTIVE or saved.check_failed:
                    state = "needs_attention"
                elif not verified_at or verified_at < timezone.now() - timedelta(hours=1):
                    state = "stale"
                else:
                    state = "verified"
        return Response({
            "status": state,
            "reset_enabled": reset_enabled,
            "last_verified_at": verified_at,
        })

    @action(detail=True, methods=["post"], url_path="issue-installer-token")
    @sensitive_variables()
    def issue_installer_token(self, request, pk=None):
        require_account_permission(request.user, "manage_connections")
        from .account_connection_codes import issue_registration_token

        if not has_full_account_access(request.user):
            raise PermissionDenied("Only platform administrators can issue installer tokens.")
        deployment = get_object_or_404(Deployment, pk=pk, status=Deployment.Status.ACTIVE)
        serializer = InstallerTokenRequest(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        confirm_password(request.user, values["current_password"])
        try:
            token, expires_at = issue_registration_token(
                deployment.pk, actor=request.user, allow_password_changes=values["allow_password_changes"],
            )
        except Deployment.DoesNotExist:
            raise ValidationError({"detail": "This system is no longer active."}) from None
        except DiscoveryError as error:
            raise ValidationError({"detail": str(error)}) from None
        return Response({"token": token, "expires_at": expires_at}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="register-connector",
            authentication_classes=[], permission_classes=[AllowAny], parser_classes=[JSONParser])
    @sensitive_variables()
    def register_connector(self, request, pk=None):
        from .account_connection_codes import register_connector

        if not request.is_secure():
            raise PermissionDenied("Connector registration requires HTTPS.")
        serializer = ConnectorRegistration(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            deployment, count = register_connector(pk, values.pop("token"), values)
        except DiscoveryError as error:
            raise ValidationError({"detail": str(error)}) from None
        return Response({
            "verified_accounts": count,
            "reset_verified": bool(values.get("reset_key_id")),
            "shared_admin_found": ManagedDeploymentAccount.objects.filter(
                deployment=deployment, is_rotation_account=True,
            ).exists(),
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="issue-connection-code")
    @sensitive_variables()
    def issue_connection_code(self, request, pk=None):
        require_account_permission(request.user, "manage_connections")
        from .account_connection_codes import issue_connection_code

        if not has_full_account_access(request.user):
            raise PermissionDenied("Only platform administrators can issue connection codes.")
        deployment = get_object_or_404(Deployment, pk=pk, status=Deployment.Status.ACTIVE)
        serializer = ConnectorEnrollment(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        confirm_password(request.user, values.pop("current_password"))
        values.pop("check_only")
        try:
            code, expires_at = issue_connection_code(deployment.pk, values, actor=request.user)
        except Deployment.DoesNotExist:
            raise ValidationError({"detail": "This system is no longer active."}) from None
        except DiscoveryError as error:
            raise ValidationError({"detail": str(error)}) from None
        return Response({"code": code, "expires_at": expires_at}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="connect-with-code")
    @sensitive_variables()
    def connect_with_code(self, request, pk=None):
        require_account_permission(request.user, "manage_connections")
        from .account_connection_codes import redeem_connection_code

        if not has_full_account_access(request.user):
            raise PermissionDenied("Only platform administrators can connect a deployment.")
        deployment = get_object_or_404(Deployment, pk=pk, status=Deployment.Status.ACTIVE)
        serializer = RedeemConnectionCode(data=request.data)
        serializer.is_valid(raise_exception=True)
        confirm_password(request.user, serializer.validated_data["current_password"])
        try:
            count, reset_verified = redeem_connection_code(
                deployment.pk, serializer.validated_data["code"], actor=request.user,
            )
        except DiscoveryError as error:
            raise ValidationError({"detail": str(error)}) from None
        shared_admin_found = ManagedDeploymentAccount.objects.filter(
            deployment=deployment, is_rotation_account=True,
        ).exists()
        return Response({
            "verified_accounts": count, "reset_verified": reset_verified, "enrolled": True,
            "shared_admin_found": shared_admin_found,
        })

    @action(detail=True, methods=["post"])
    @sensitive_variables("request", "serializer", "values")
    def enroll(self, request, pk=None):
        require_account_permission(request.user, "manage_connections")
        from .account_discovery import DiscoveryError
        from .account_enrollment import save_deployment_enrollment

        if not has_full_account_access(request.user):
            raise PermissionDenied("Only platform administrators can connect a deployment.")
        deployment = get_object_or_404(Deployment, pk=pk, status=Deployment.Status.ACTIVE)
        serializer = ConnectorEnrollment(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        confirm_password(request.user, values.pop("current_password"))
        try:
            count = save_deployment_enrollment(deployment, actor=request.user, **values)
        except DiscoveryError as error:
            raise ValidationError({"detail": str(error)}) from None
        return Response({
            "verified_accounts": count,
            "reset_verified": bool(values.get("reset_key_id")),
            "enrolled": not values["check_only"],
        })

    @action(detail=True, methods=["post"], url_path="revoke-connection")
    @sensitive_variables()
    def revoke_connection(self, request, pk=None):
        require_account_permission(request.user, "manage_connections")
        if not has_full_account_access(request.user):
            raise PermissionDenied("Only platform administrators can revoke a connection.")
        serializer = PasswordConfirmation(data=request.data)
        serializer.is_valid(raise_exception=True)
        confirm_password(request.user, serializer.validated_data["current_password"])
        with transaction.atomic():
            deployment = get_object_or_404(Deployment.objects.select_for_update(), pk=pk)
            connection = get_object_or_404(DeploymentConnectorCredentials.objects.select_for_update(), deployment=deployment)
            DeploymentConnectionCode.objects.filter(deployment=deployment).delete()
            if not connection.encrypted_credentials:
                return Response(status=status.HTTP_204_NO_CONTENT)
            connection.encrypted_credentials = ""
            connection.check_failed = True
            connection.save(update_fields=["encrypted_credentials", "check_failed"])
            AuditLog.objects.create(
                actor=request.user, action=AuditLog.Action.UPDATE,
                model_label="systems.DeploymentConnectorCredentials", object_id=str(connection.pk),
                object_repr="Account connection revoked",
                changes={"deployment_id": deployment.pk},
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=True,
        methods=["post"],
        url_path="lookup-account",
        throttle_classes=[
            *api_settings.DEFAULT_THROTTLE_CLASSES,
            AccountEmailLookupThrottle,
        ],
    )
    @sensitive_variables()
    def lookup_account(self, request, pk=None):
        require_account_permission(request.user, "verify_accounts")
        from .account_email_lookup import lookup_deployment_account

        deployment = get_object_or_404(
            operator_deployments(request.user).filter(
                can_request=True,
            ),
            pk=pk,
        )

        serializer = AccountEmailLookupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = lookup_deployment_account(
            deployment,
            serializer.validated_data["email"],
        )

        current_user = get_user_model().objects.filter(
            pk=request.user.pk,
            is_active=True,
        ).first()

        if current_user is None:
            raise PermissionDenied("Account access is unavailable.")

        get_object_or_404(
            operator_deployments(current_user).filter(
                can_request=True,
            ),
            pk=deployment.pk,
        )

        return Response({
            "deployment_id": deployment.pk,
            **result,
        })

    @action(
        detail=True,
        methods=["post"],
        url_path="lookup-alternative-account",
        throttle_classes=[
            *api_settings.DEFAULT_THROTTLE_CLASSES,
            AccountEmailLookupThrottle,
        ],
    )
    @sensitive_variables()
    def lookup_alternative_account(self, request, pk=None):
        require_account_permission(request.user, "verify_accounts")
        from .account_email_lookup import lookup_deployment_account

        deployment = get_object_or_404(
            operator_deployments(request.user).filter(
                can_request=True,
            ),
            pk=pk,
        )

        serializer = AccountEmailLookupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = lookup_deployment_account(
            deployment,
            serializer.validated_data["email"],
            alternative=True,
        )

        current_user = get_user_model().objects.filter(
            pk=request.user.pk,
            is_active=True,
        ).first()

        if current_user is None:
            raise PermissionDenied("Account access is unavailable.")

        get_object_or_404(
            operator_deployments(current_user).filter(
                can_request=True,
            ),
            pk=deployment.pk,
        )

        return Response({
            "deployment_id": deployment.pk,
            **result,
        })

    @action(detail=True, methods=["post"], url_path="refresh-connection")
    @sensitive_variables()
    def refresh_connection(self, request, pk=None):
        require_account_permission(request.user, "verify_accounts")
        from .account_enrollment import verify_saved_connection

        deployment = get_object_or_404(
            operator_deployments(request.user).filter(can_request=True), pk=pk, status=Deployment.Status.ACTIVE,
        )
        serializer = PasswordConfirmation(data=request.data)
        serializer.is_valid(raise_exception=True)
        confirm_password(request.user, serializer.validated_data["current_password"])
        try:
            count, reset_verified = verify_saved_connection(deployment, actor=request.user)
        except DiscoveryError as error:
            detail = str(error) if has_full_account_access(request.user) else (
                "Connection check failed. Contact your technical administrator."
            )
            raise ValidationError({"detail": detail}) from None
        return Response({"verified_accounts": count, "reset_verified": reset_verified, "enrolled": True})

    @action(detail=True)
    @sensitive_variables("saved")
    def accounts(self, request, pk=None):
        require_account_permission(request.user, "access")
        from .account_connector_credentials import saved_connector_credentials

        deployment = get_object_or_404(operator_deployments(request.user), pk=pk)
        serializer = AccountSearch(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        queryset = ManagedDeploymentAccount.objects.filter(
            deployment=deployment, deployment__status=Deployment.Status.ACTIVE,
            deployment__deploymentaccountdiscoverystate__environment_url=deployment.environment_url,
        ).order_by("display_name", "pk")
        manage_access = has_full_account_access(request.user)
        if manage_access:
            queryset = queryset.annotate(pending_access=Subquery(StaffAccessOperation.objects.filter(
                account_id=OuterRef("pk"), outcome="pending",
            ).order_by("created_at").values("enabled")[:1]))
        search = serializer.validated_data.get("search")
        if search:
            queryset = queryset.filter(Q(display_name__icontains=search) | Q(remote_id__icontains=search))
        page = self.paginate_queryset(queryset)
        try:
            saved = saved_connector_credentials(deployment)
            reset_configured = saved is None or (
                bool(saved["reset_key_id"])
                and not DeploymentConnectorCredentials.objects.filter(deployment=deployment, check_failed=True).exists()
            )
        except DiscoveryError:
            reset_configured = False
        return self.get_paginated_response(ManagedAccountSerializer(
            page, many=True, context={
                "stale_before": timezone.now() - timedelta(hours=1),
                "manage_access": manage_access,
                "reset_configured": reset_configured,
            },
        ).data)

    @action(
        detail=False,
        methods=["get"],
        url_path="rotation-recovery",
        throttle_classes=[AccountEmailLookupThrottle],
    )
    @method_decorator(never_cache)
    def rotation_recovery(self, request):
        require_account_permission(request.user, "access")
        from .account_management_models import AlternativeRotationTarget

        key = serializers.UUIDField().run_validation(
            request.query_params.get("key"),
        )
        mode = serializers.ChoiceField(choices=[
            "shared-bulk",
            "alternative-bulk",
            "alternative-individual",
        ]).run_validation(request.query_params.get("mode"))

        user = get_object_or_404(
            get_user_model().objects.filter(is_active=True),
            pk=request.user.pk,
        )

        allowed = operator_deployments(user).filter(
            can_request=True,
        ).values("pk")

        if mode == "alternative-individual":
            matches = list(
                AlternativeRotationTarget.objects.filter(
                    requester=user,
                    idempotency_key=key,
                    bulk_operation__isnull=True,
                    deployment_id__in=allowed,
                ).values_list("pk", flat=True)[:2]
            )
            if len(matches) != 1:
                return Response({"status": "unresolved"})

            operation_id = matches[0]
        else:
            operations = BulkRotationRequest.objects.filter(
                requester=user,
                idempotency_key=key,
            )

            if mode == "alternative-bulk":
                operations = operations.filter(
                    alternative_jobs__deployment_id__in=allowed,
                )
            else:
                operations = operations.filter(
                    alternative_jobs__isnull=True,
                    jobs__account__deployment_id__in=allowed,
                )

            operation_id = operations.values_list(
                "pk", flat=True,
            ).distinct().first()

            if operation_id is None:
                return Response({"status": "unresolved"})

        return Response({
            "status": "found",
            "id": operation_id,
            "mode": mode,
        })

    @action(
        detail=False,
        methods=["get"],
        url_path="password-vault",
    )
    @method_decorator(never_cache)
    def password_vault(self, request):
        require_account_permission(request.user, "view_vault")
        from .account_management_models import AlternativeRotationTarget
        from .password_vault import (
            shared_vault_record,
            alternative_vault_record,
        )

        user = get_object_or_404(
            get_user_model().objects.filter(is_active=True),
            pk=request.user.pk,
        )

        if not has_full_account_access(user):
            raise PermissionDenied("Password vault access is restricted.")

        accounts = ManagedDeploymentAccount.objects.filter(
            is_rotation_account=True,
            enabled=True,
            protected=False,
            eligible_admin=True,
        ).select_related(
            "deployment__project",
            "deployment__system",
            "deployment__client",
        ).order_by("deployment_id", "pk")

        records = []

        for account in accounts:
            try:
                source, operation, changed_at = shared_vault_record(account)
            except ValidationError:
                continue

            deployment = account.deployment
            records.append({
                "account": account.pk,
                "deployment": deployment.pk,
                "name": (
                    deployment.project
                    or deployment.system
                    or deployment.client
                ).name,
                "administrator": "codverts@gmail.com",
                "origin": deployment.environment_url,
                "source": source,
                "operation_id": str(
                    operation.request_id
                    if source == "shared-individual"
                    else operation.pk
                ),
                "changed_at": changed_at,
            })

        alternatives = AlternativeRotationTarget.objects.filter(
            state="password_changed",
        ).exclude(encrypted_password="").select_related(
            "deployment__project",
            "deployment__system",
            "deployment__client",
        ).order_by("-created_at", "-pk")

        for operation in alternatives:
            try:
                alternative_vault_record(operation)
            except ValidationError:
                continue

            deployment = operation.deployment

            records.append({
                "account": None,
                "deployment": deployment.pk,
                "name": (
                    deployment.project
                    or deployment.system
                    or deployment.client
                ).name,
                "administrator": operation.administrator_email,
                "origin": deployment.environment_url,
                "source": "alternative",
                "operation_id": str(operation.pk),
                "changed_at": operation.completed_at or operation.created_at,
            })

        records.sort(key=lambda record: (
            record["name"].lower(),
            record["administrator"].lower(),
        ))

        return Response({"results": records})

    @action(
        detail=False,
        methods=["post"],
        url_path="password-vault/unlock",
        parser_classes=[JSONParser],
        throttle_classes=[AccountEmailLookupThrottle],
    )
    @method_decorator(never_cache)
    @sensitive_variables()
    def unlock_password_vault(self, request):
        from .vault_sessions import unlock_vault

        serializer = PasswordConfirmation(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(unlock_vault(
            request, serializer.validated_data["current_password"],
        ))

    @action(
        detail=False,
        methods=["post"],
        url_path="password-vault/lock",
    )
    @method_decorator(never_cache)
    def lock_password_vault(self, request):
        from .vault_sessions import lock_vault

        lock_vault(request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=False,
        methods=["post"],
        url_path="password-vault/revoke",
    )
    @method_decorator(never_cache)
    def revoke_password_vault(self, request):
        from .vault_sessions import revoke_vault_session

        revoke_vault_session(request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=False,
        methods=["post"],
        url_path="password-vault/reveal",
        parser_classes=[JSONParser],
        throttle_classes=[AccountEmailLookupThrottle],
    )
    @method_decorator(never_cache)
    @sensitive_variables()
    def reveal_vault_password(self, request):
        require_account_permission(request.user, "reveal_passwords")
        from .account_management_models import AlternativeRotationTarget
        from .password_vault import (
            shared_vault_record,
            alternative_vault_record,
            reveal_operation_password,
            verify_live_vault_identity,
            require_vault_connector_snapshot,
        )
        from .rotation_concurrency import lock_rotation_deployments

        from .vault_sessions import require_vault_session

        class RevealPasswordSerializer(serializers.Serializer):
            unlock_token = serializers.CharField(
                max_length=128, write_only=True,
            )
            account = serializers.IntegerField(
                min_value=1, required=False, allow_null=True,
            )
            operation_id = serializers.UUIDField()
            source = serializers.ChoiceField(
                choices=["shared-individual", "shared-bulk", "alternative"],
            )

            def validate(self, values):
                if values["source"] != "alternative" and not values.get("account"):
                    raise serializers.ValidationError("An account is required.")
                return values

        serializer = RevealPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data

        user = get_object_or_404(
            get_user_model().objects.filter(is_active=True),
            pk=request.user.pk,
        )

        if not has_full_account_access(user):
            raise PermissionDenied("Password vault access is restricted.")

        require_vault_session(request, user, values["unlock_token"])

        if values["source"] == "alternative":
            visible = get_object_or_404(
                AlternativeRotationTarget,
                pk=values["operation_id"],
            )

            alternative_vault_record(visible)
            connector_snapshot = verify_live_vault_identity(
                visible.deployment,
                visible.administrator_email,
                visible.remote_id,
                alternative=True,
            )

            with transaction.atomic():
                lock_rotation_deployments([visible.deployment_id])
                require_vault_connector_snapshot(
                    visible.deployment_id, connector_snapshot,
                )

                user = get_object_or_404(
                    get_user_model().objects.filter(is_active=True),
                    pk=user.pk,
                )

                if not has_full_account_access(user):
                    raise PermissionDenied("Password vault access is restricted.")

                operation = AlternativeRotationTarget.objects.select_for_update().get(
                    pk=visible.pk,
                )

                alternative_vault_record(operation)

                if (
                    operation.deployment_id != visible.deployment_id
                    or operation.remote_id != visible.remote_id
                    or operation.administrator_email != visible.administrator_email
                    or operation.installation_id != visible.installation_id
                    or operation.environment_url != visible.environment_url
                ):
                    raise ValidationError("The administrator identity has changed.")

                require_account_permission(user, "reveal_passwords")
                require_vault_session(
                    request, user, values["unlock_token"], lock=True,
                )
                password = reveal_operation_password("alternative", operation)

                AuditLog.objects.create(
                    actor=user,
                    action=AuditLog.Action.UPDATE,
                    model_label="systems.AlternativeRotationTarget",
                    object_id=str(operation.pk),
                    object_repr="Administrator vault password retrieved",
                    changes={
                        "deployment_id": operation.deployment_id,
                        "operation_id": str(operation.pk),
                        "source": "alternative",
                    },
                )

            response = Response({"password": password})
            response["Cache-Control"] = "no-store"
            return response

        visible = get_object_or_404(
            ManagedDeploymentAccount,
            pk=values["account"],
        )

        source, candidate, _ = shared_vault_record(visible)

        candidate_id = (
            candidate.request_id
            if source == "shared-individual"
            else candidate.pk
        )

        if (
            source != values["source"]
            or str(candidate_id) != str(values["operation_id"])
        ):
            raise ValidationError(
                "The password record has changed. Refresh the vault."
            )

        connector_snapshot = verify_live_vault_identity(
            visible.deployment,
            "codverts@gmail.com",
            visible.remote_id,
        )

        with transaction.atomic():
            lock_rotation_deployments([visible.deployment_id])
            require_vault_connector_snapshot(
                visible.deployment_id, connector_snapshot,
            )

            user = get_object_or_404(
                get_user_model().objects.filter(is_active=True),
                pk=user.pk,
            )

            if not has_full_account_access(user):
                raise PermissionDenied("Password vault access is restricted.")

            account = ManagedDeploymentAccount.objects.select_for_update().get(
                pk=visible.pk,
            )

            if (
                account.remote_id != visible.remote_id
                or account.deployment_id != visible.deployment_id
            ):
                raise ValidationError("The administrator identity has changed.")

            source, operation, changed_at = shared_vault_record(account)

            if (
                source != values["source"]
                or str(
                    operation.request_id
                    if source == "shared-individual"
                    else operation.pk
                ) != str(values["operation_id"])
            ):
                raise ValidationError(
                    "The password record has changed. Refresh the vault.",
                )

            require_account_permission(user, "reveal_passwords")
            require_vault_session(
                request, user, values["unlock_token"], lock=True,
            )
            password = reveal_operation_password(source, operation)

            AuditLog.objects.create(
                actor=user,
                action=AuditLog.Action.UPDATE,
                model_label="systems.ManagedDeploymentAccount",
                object_id=str(account.pk),
                object_repr="Administrator vault password retrieved",
                changes={
                    "deployment_id": account.deployment_id,
                    "operation_id": str(values["operation_id"]),
                    "source": source,
                },
            )

        response = Response({"password": password})
        response["Cache-Control"] = "no-store"
        return response


    @staticmethod
    def alternative_rotation_result(target):
        return {
            "id": target.pk,
            "deployment": target.deployment_id,
            "email": target.administrator_email,
            "state": target.state,
            "reason": target.reason,
            "created_at": target.created_at,
            "submitted_at": target.submitted_at,
            "completed_at": target.completed_at,
            "checked_at": target.checked_at,
        }

    @action(
        detail=True,
        methods=["post"],
        url_path="alternative-rotation",
        parser_classes=[JSONParser],
        throttle_classes=[AccountEmailLookupThrottle],
    )
    @method_decorator(never_cache)
    @sensitive_variables()
    def alternative_rotation(self, request, pk=None):
        require_account_permission(request.user, "rotate_password")
        from .alternative_rotation import create_alternative_rotation

        deployment = get_object_or_404(
            operator_deployments(request.user).filter(can_request=True),
            pk=pk,
        )

        serializer = CreateAlternativeRotationRequest(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data

        target, created = create_alternative_rotation(
            requester=request.user,
            deployment_id=deployment.pk,
            email=values["email"],
            password=values["new_password"],
            reason=values["reason"],
            idempotency_key=values["idempotency_key"],
            current_password=values["current_password"],
        )

        response = Response(
            self.alternative_rotation_result(target),
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
        response["Cache-Control"] = "no-store"
        return response

    @action(detail=False, url_path="alternative-rotation-requests")
    def alternative_rotation_requests(self, request):
        require_account_permission(request.user, "view_history")
        from .account_management_models import AlternativeRotationTarget

        targets = AlternativeRotationTarget.objects.filter(
            requester=request.user,
            deployment_id__in=operator_deployments(request.user).filter(
                can_request=True,
            ).values("pk"),
            bulk_operation__isnull=True,
        ).order_by("-created_at", "-pk")

        page = self.paginate_queryset(targets)

        response = self.get_paginated_response([
            self.alternative_rotation_result(target)
            for target in page
        ])
        response["Cache-Control"] = "no-store"
        return response

    @action(
        detail=False,
        url_path=r"alternative-rotation-requests/(?P<operation_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})",
    )
    def alternative_rotation_detail(self, request, operation_id=None):
        require_account_permission(request.user, "view_history")
        from .account_management_models import AlternativeRotationTarget

        target = get_object_or_404(
            AlternativeRotationTarget.objects.filter(
                requester=request.user,
                bulk_operation__isnull=True,
                deployment_id__in=operator_deployments(request.user).filter(
                    can_request=True,
                ).values("pk"),
            ),
            pk=operation_id,
        )

        response = Response(self.alternative_rotation_result(target))
        response["Cache-Control"] = "no-store"
        return response

    @action(
        detail=False,
        methods=["post"],
        url_path=r"alternative-rotation-requests/(?P<operation_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/check",
        throttle_classes=[AccountEmailLookupThrottle],
    )
    @method_decorator(never_cache)
    def check_alternative_rotation(self, request, operation_id=None):
        require_account_permission(request.user, "rotate_password")
        from .account_management_models import AlternativeRotationTarget
        from .alternative_rotation_worker import reconcile_uncertain_target

        target = get_object_or_404(
            AlternativeRotationTarget.objects.filter(
                requester=request.user,
                bulk_operation__isnull=True,
                deployment_id__in=operator_deployments(request.user).filter(
                    can_request=True,
                ).values("pk"),
            ),
            pk=operation_id,
        )

        reconcile_uncertain_target(target)

        current_user = get_object_or_404(
            get_user_model().objects.filter(is_active=True),
            pk=request.user.pk,
        )

        get_object_or_404(
            operator_deployments(current_user).filter(can_request=True),
            pk=target.deployment_id,
        )

        target.refresh_from_db()

        response = Response(self.alternative_rotation_result(target))
        response["Cache-Control"] = "no-store"
        return response

    @action(
        detail=False,
        methods=["get", "post"],
        url_path="alternative-bulk-rotation-requests",
        parser_classes=[JSONParser],
        throttle_classes=[AccountEmailLookupThrottle],
    )
    @method_decorator(never_cache)
    @sensitive_variables()
    def alternative_bulk_rotation_requests(self, request):
        require_account_permission(
            request.user,
            "view_history" if request.method == "GET" else "bulk_rotate",
        )
        from .alternative_bulk_rotation import create_alternative_bulk_rotation

        if request.method == "GET":
            allowed = operator_deployments(request.user).filter(
                can_request=True,
            ).values("pk")

            operations = BulkRotationRequest.objects.filter(
                requester=request.user,
                alternative_jobs__deployment_id__in=allowed,
            ).distinct().order_by("-created_at", "-pk")

            page = self.paginate_queryset(operations)

            return self.get_paginated_response([
                {
                    "id": operation.pk,
                    "reason": operation.reason,
                    "created_at": operation.created_at,
                }
                for operation in page
            ])

        serializer = CreateAlternativeBulkRotationRequest(data=request.data)
        serializer.is_valid(raise_exception=True)

        operation, created = create_alternative_bulk_rotation(
            requester=request.user,
            **serializer.validated_data,
        )

        return Response(
            {
                "id": operation.pk,
                "target_count": len(operation.targets),
                "requires_approval": False,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(
        detail=False,
        url_path=r"alternative-bulk-rotation-requests/(?P<operation_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})",
    )
    @method_decorator(never_cache)
    def alternative_bulk_rotation_detail(self, request, operation_id=None):
        require_account_permission(request.user, "view_history")
        allowed = operator_deployments(request.user).filter(
            can_request=True,
        ).values("pk")

        operation = get_object_or_404(
            BulkRotationRequest.objects.filter(
                requester=request.user,
                alternative_jobs__deployment_id__in=allowed,
            ).distinct(),
            pk=operation_id,
        )

        jobs = operation.alternative_jobs.filter(
            deployment_id__in=allowed,
        ).select_related(
            "deployment__project",
            "deployment__system",
            "deployment__client",
        ).order_by("deployment_id")

        return Response({
            "id": operation.pk,
            "reason": operation.reason,
            "created_at": operation.created_at,
            "results": [
                {
                    **self.alternative_rotation_result(job),
                    "origin": job.environment_url,
                    "name": (
                        job.deployment.project
                        or job.deployment.system
                        or job.deployment.client
                    ).name,
                }
                for job in jobs
            ],
        })

    @action(
        detail=False,
        methods=["post"],
        url_path=r"alternative-bulk-rotation-result/(?P<target_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/check",
        throttle_classes=[AccountEmailLookupThrottle],
    )
    @method_decorator(never_cache)
    @sensitive_variables()
    def check_alternative_bulk_rotation_result(self, request, target_id=None):
        require_account_permission(request.user, "bulk_rotate")
        from .account_management_models import AlternativeRotationTarget
        from .alternative_rotation_worker import reconcile_uncertain_target

        serializer = PasswordConfirmation(data=request.data)
        serializer.is_valid(raise_exception=True)

        confirm_password(
            request.user,
            serializer.validated_data["current_password"],
        )

        allowed = operator_deployments(request.user).filter(
            can_request=True,
        ).values("pk")

        target = get_object_or_404(
            AlternativeRotationTarget,
            pk=target_id,
            requester=request.user,
            bulk_operation__isnull=False,
            deployment_id__in=allowed,
        )

        reconcile_uncertain_target(target)

        current_user = get_object_or_404(
            get_user_model().objects.filter(is_active=True),
            pk=request.user.pk,
        )

        get_object_or_404(
            operator_deployments(current_user).filter(can_request=True),
            pk=target.deployment_id,
        )

        target.refresh_from_db()

        return Response(self.alternative_rotation_result(target))

    @action(detail=True, methods=["post"], url_path="staff-access")
    @sensitive_variables("request", "serializer", "values")
    def staff_access(self, request, pk=None):
        require_account_permission(request.user, "manage_access")
        from .staff_access import change_staff_access

        if not has_full_account_access(request.user):
            raise PermissionDenied("Only platform administrators can change staff access.")
        deployment = get_object_or_404(Deployment, pk=pk, status=Deployment.Status.ACTIVE)
        serializer = StaffAccessChange(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        confirm_password(request.user, values.pop("current_password"))
        operation = change_staff_access(deployment, request.user, **values)
        return Response({"id": operation.pk, "outcome": operation.outcome})
