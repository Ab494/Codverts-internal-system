import json
import os
from datetime import timedelta

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import ValidationError

from .account_connector_credentials import saved_connector_credentials
from .account_discovery import DiscoveryClient, DiscoveryError, parse_origin
from .account_management import operator_deployments, verify_target
from .account_management_models import (
    AdminResetDispatch, AdminResetEvent, AdminResetRequest, DeploymentAccountDiscoveryState,
)
from .account_reset_config import configured_reset_deployments
from .account_reset_queue import StagingResetScope

ALTERNATIVE_ACTION = "set_alternative_admin_password"
DIRECT_RESULTS = {"password_changed", "password_rejected", "target_ineligible"}
TERMINAL = DIRECT_RESULTS | {"link_sent", "expired"}
REMOTE_STATES = TERMINAL | {"queued", "processing", "needs_review"}
STAFF_OUTCOMES = {
    True: {"access_restored", "restore_ineligible"},
    False: {"access_suspended", "suspend_ineligible"},
}
NO_RESUBMIT = {"queued", "processing", "needs_review", "blocked"}


class DispatchBlocked(DiscoveryError):
    pass


class ApprovalExpired(DispatchBlocked):
    pass


class ResetConnectorClient(DiscoveryClient):
    def get_receipt(self, operation_id, *, states=REMOTE_STATES):
        status, response = self.request("GET", f"/v1/operations/{operation_id}", accepted_statuses=(200, 404))
        if status == 404:
            if response == {"code": "operation_not_found"}:
                return None
            raise DiscoveryError("The connector did not confirm that the operation was missing.")
        return self.validate_receipt(operation_id, response, states=states)

    def submit(self, operation_id, remote_id):
        body = json.dumps({"id": str(operation_id), "action": "send_admin_reset", "account_id": remote_id},
                          separators=(",", ":")).encode("utf-8")
        _, response = self.request("POST", "/v1/operations", body=body, accepted_statuses=(200, 202))
        return self.validate_receipt(operation_id, response)

    def validate_receipt(self, operation_id, value, *, states=REMOTE_STATES):
        if not isinstance(value, dict) or value.get("action") == ALTERNATIVE_ACTION:
            raise DiscoveryError("The connector returned an invalid legacy receipt.")

        state = value.get("status")
        if value.get("id") != str(operation_id) or not isinstance(state, str) or state not in states:
            raise DiscoveryError("The connector returned an invalid operation receipt.")
        return state

    def set_staff_access(self, operation_id, remote_id, enabled):
        body = json.dumps({
            "id": str(operation_id), "action": "set_staff_access", "account_id": remote_id, "enabled": enabled,
        }, separators=(",", ":")).encode("utf-8")
        _, value = self.request("POST", "/v1/operations", body=body, accepted_statuses=(200,))
        return self.validate_receipt(operation_id, value, states=STAFF_OUTCOMES[enabled])

    @sensitive_variables("password", "body")
    def set_password(self, operation_id, remote_id, password):
        body = json.dumps({
            "id": str(operation_id), "action": "set_admin_password", "account_id": remote_id, "password": password,
        }, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        _, value = self.request("POST", "/v1/operations", body=body, accepted_statuses=(200,))
        state = self.validate_receipt(operation_id, value)
        if state not in DIRECT_RESULTS:
            raise DiscoveryError("The connector returned an unexpected password change receipt.")
        return state


    @staticmethod
    def validate_alternative_identity(remote_id, email):
        if (
            not isinstance(remote_id, str)
            or not remote_id.strip()
            or len(remote_id) > 255
            or any(ord(char) < 32 for char in remote_id)
        ):
            raise DiscoveryError("Invalid administrator identity.")

        if not isinstance(email, str):
            raise DiscoveryError("Invalid administrator email.")

        email = email.strip().lower()

        if len(email) > 254 or email == "codverts@gmail.com":
            raise DiscoveryError("Invalid alternative administrator email.")

        try:
            validate_email(email)
        except DjangoValidationError:
            raise DiscoveryError("Invalid administrator email.") from None

        return email

    def validate_alternative_receipt(
        self, operation_id, remote_id, email, value,
    ):
        expected = {
            "id": str(operation_id),
            "action": ALTERNATIVE_ACTION,
            "account_id": remote_id,
            "email": email,
        }

        if (
            not isinstance(value, dict)
            or set(value) != set(expected) | {"status"}
            or any(value.get(key) != item for key, item in expected.items())
        ):
            raise DiscoveryError("The connector receipt identity does not match.")

        state = value.get("status")

        if not isinstance(state, str) or state not in DIRECT_RESULTS:
            raise DiscoveryError("Invalid alternative password change outcome.")

        return state

    @sensitive_variables("password", "body")
    def set_alternative_password(
        self, operation_id, remote_id, email, password,
    ):
        email = self.validate_alternative_identity(remote_id, email)

        if (
            not isinstance(password, str)
            or not 1 <= len(password) <= 256
            or chr(0) in password
        ):
            raise DiscoveryError("Invalid replacement password.")

        try:
            body = json.dumps({
                "id": str(operation_id),
                "action": ALTERNATIVE_ACTION,
                "account_id": remote_id,
                "email": email,
                "password": password,
            }, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        except UnicodeError:
            raise DiscoveryError("Invalid replacement password.") from None

        _, value = self.request(
            "POST", "/v1/operations",
            body=body, accepted_statuses=(200,),
        )

        return self.validate_alternative_receipt(
            operation_id, remote_id, email, value,
        )

    def get_alternative_receipt(self, operation_id, remote_id, email):
        email = self.validate_alternative_identity(remote_id, email)

        status, value = self.request(
            "GET", f"/v1/operations/{operation_id}",
            accepted_statuses=(200, 404),
        )

        if status == 404:
            if value == {"code": "operation_not_found"}:
                return None

            raise DiscoveryError("The connector did not confirm a missing operation.")

        return self.validate_alternative_receipt(
            operation_id, remote_id, email, value,
        )


@sensitive_variables()
def alternative_reset_client(deployment):
    saved = saved_connector_credentials(deployment)

    if not saved or not saved["reset_key_id"] or not saved["reset_secret"]:
        raise DiscoveryError("Alternative password changes require saved write credentials.")

    return ResetConnectorClient(
        deployment.environment_url,
        saved["mount"],
        saved["installation"],
        saved["reset_key_id"],
        saved["reset_secret"],
    )


@sensitive_variables()
def direct_reset_client(deployment):
    saved = saved_connector_credentials(deployment)
    if saved is not None:
        if not saved["reset_key_id"]:
            return None
        return ResetConnectorClient(
            deployment.environment_url, saved["mount"], saved["installation"],
            saved["reset_key_id"], saved["reset_secret"],
        )
    targets = configured_reset_deployments()
    if targets is not None:
        target = targets.get(deployment.pk)
        if target is None or target.scope.environment_url != deployment.environment_url:
            return None
        return ResetConnectorClient(
            target.scope.environment_url, target.mount, target.scope.installation_id, target.key_id, target.secret,
        )
    scope = StagingResetScope.configured()
    key_id = os.environ.get("CODVERTS_RESET_DIRECT_KEY_ID", "")
    if not key_id or not scope.matches(deployment.pk, deployment.environment_url, scope.installation_id):
        return None
    return ResetConnectorClient(
        scope.environment_url, os.environ.get("CODVERTS_RESET_DIRECT_MOUNT", "/connect"), scope.installation_id,
        key_id, os.environ.get("CODVERTS_RESET_STAGING_SECRET", ""),
    )


@sensitive_variables("password")
def apply_direct_reset(dispatch, client, password):
    try:
        prepared = prepare_dispatch(dispatch.request_id)
        if prepared.installation_id != client.installation or parse_origin(prepared.environment_url) != client.host:
            raise DispatchBlocked("The reset client does not match the verified deployment.")
        verify_dispatch_authorization(prepared.request)
        state = client.set_password(prepared.request_id, prepared.remote_id, password)
    except (DispatchBlocked, ValidationError):
        state = "blocked"
    except DiscoveryError:
        # The caller can inspect the receipt later. Never replay a password.
        return
    record_receipt(dispatch, state)


@transaction.atomic
def prepare_dispatch(operation_id):
    from .rotation_concurrency import (
        lock_rotation_deployments,
        ensure_no_alternative_rotation,
    )

    deployment_id = AdminResetRequest.objects.values_list(
        "account__deployment_id", flat=True,
    ).get(pk=operation_id)

    lock_rotation_deployments([deployment_id])

    reset = AdminResetRequest.objects.select_for_update().select_related(
        "account__deployment", "requester",
    ).get(pk=operation_id)
    direct = reset.status == AdminResetRequest.Status.AUTHORIZED and reset.decided_by_id == reset.requester_id
    legacy = (
        reset.status == AdminResetRequest.Status.APPROVED
        and reset.decided_by_id and reset.decided_by_id != reset.requester_id
    )
    if not (direct or legacy):
        raise DiscoveryError("The operation requires recorded authorization.")
    account = reset.account
    binding = DeploymentAccountDiscoveryState.objects.filter(deployment_id=account.deployment_id).first()
    if binding is None or binding.environment_url != account.deployment.environment_url:
        raise DiscoveryError("The operation requires a verified deployment binding.")
    existing = AdminResetDispatch.objects.filter(request=reset).first()
    if existing is not None:
        if (existing.installation_id, existing.environment_url, existing.remote_id) != (
            binding.installation_id, binding.environment_url, account.remote_id,
        ):
            raise DiscoveryError("The verified target changed after the operation was prepared.")
        return existing
    ensure_no_alternative_rotation([deployment_id])
    verify_dispatch_authorization(reset)
    return AdminResetDispatch.objects.create(
        request=reset, installation_id=binding.installation_id,
        environment_url=binding.environment_url, remote_id=account.remote_id,
    )


def verify_dispatch_authorization(reset):
    from django.contrib.auth import get_user_model
    from .account_permissions import has_account_permission

    requester = get_user_model().objects.filter(
        pk=reset.requester_id, is_active=True,
    ).first()

    if not has_account_permission(requester, "rotate_password"):
        raise DispatchBlocked("The requester no longer has password change permission.")

    if reset.status == AdminResetRequest.Status.APPROVED:
        approver = get_user_model().objects.filter(
            pk=reset.decided_by_id, is_active=True,
        ).first()

        if not has_account_permission(approver, "approve_rotation"):
            raise DispatchBlocked("The approver no longer has approval permission.")

    if not reset.decided_at or reset.decided_at < timezone.now() - timedelta(hours=1):
        raise ApprovalExpired("The reset authorization expired before execution.")
    account = reset.account
    verify_target(account)
    if not reset.requester.is_active or not operator_deployments(reset.requester).filter(
        pk=account.deployment_id, can_request=True,
    ).exists():
        raise DispatchBlocked("The requester no longer has access to this deployment.")
    if reset.status == AdminResetRequest.Status.APPROVED and (
        not reset.decided_by.is_active or not operator_deployments(reset.decided_by).filter(
            pk=account.deployment_id, can_approve=True,
        ).exists()
    ):
        raise DispatchBlocked("The approver no longer has access to this deployment.")


@transaction.atomic
def record_receipt(dispatch, state):
    current = AdminResetDispatch.objects.select_for_update().get(pk=dispatch.pk)
    if current.remote_status in TERMINAL or current.remote_status == "blocked":
        return current.remote_status
    if ((current.remote_status == "processing" and state in {"queued", "receipt_pending"})
            or (current.remote_status == "needs_review" and state in {"queued", "processing", "receipt_pending"})):
        state = current.remote_status
    fields = ["remote_status", "checked_at"]
    if current.remote_status == "direct_pending" and state in TERMINAL | {"blocked"}:
        current.next_attempt_at = None
        current.lease_token = None
        fields += ["next_attempt_at", "lease_token"]
    if state != current.remote_status:
        current.remote_status = state
        AdminResetEvent.objects.create(request=current.request, actor=None, action=state)
    current.checked_at = timezone.now()
    current.save(update_fields=fields)
    return state


def dispatch_reset(operation_id, client, *, before_submit=None):
    dispatch = prepare_dispatch(operation_id)
    if dispatch.installation_id != client.installation:
        raise DiscoveryError("The connector installation does not match the approved deployment.")
    if dispatch.remote_status in TERMINAL or dispatch.remote_status == "blocked":
        return dispatch.remote_status
    if dispatch.remote_status == "direct_pending":
        state = client.get_receipt(operation_id)
        return record_receipt(dispatch, state) if state in DIRECT_RESULTS else dispatch.remote_status
    try:
        state = client.get_receipt(operation_id)
    except DiscoveryError:
        record_receipt(dispatch, "receipt_pending")
        raise
    if state is None:
        if dispatch.remote_status in NO_RESUBMIT:
            return record_receipt(dispatch, "needs_review")
        # A permission change must not block reading a prior receipt, but it blocks a fresh submission.
        reset = AdminResetRequest.objects.select_related("account__deployment").get(pk=operation_id)
        verify_dispatch_authorization(reset)
        prepare_dispatch(operation_id)
        if before_submit is not None:
            before_submit()
        try:
            state = client.submit(operation_id, dispatch.remote_id)
        except DiscoveryError:
            record_receipt(dispatch, "receipt_pending")
            raise
    return record_receipt(dispatch, state)
