from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.clients.models import Client

from .account_connector_credentials import encrypt_enrollment
from .account_management_models import (
    AlternativeRotationTarget,
    DeploymentAccountDiscoveryState,
    DeploymentAccountGrant,
    DeploymentConnectorCredentials,
)
from .alternative_rotation import create_alternative_rotation
from .alternative_rotation_secrets import decrypt_rotation_password
from .models import Deployment


@override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key())
class AlternativeRotationCreationTests(TransactionTestCase):
    password = "Synthetic-New-Password!42"
    current_password = "fixture-password"

    def setUp(self):
        self.operator = get_user_model().objects.create_user(
            email="operator@example.test",
            password=self.current_password,
        )

        self.outsider = get_user_model().objects.create_user(
            email="outsider@example.test",
            password=self.current_password,
        )

        from .account_test_helpers import grant_account_permissions

        grant_account_permissions(
            self.operator,
            "verify_accounts", "rotate_password",
            "bulk_rotate", "view_history",
        )
        grant_account_permissions(
            self.outsider,
            "rotate_password", "bulk_rotate", "view_history",
        )

        client = Client.objects.create(name="Rotation fixture")

        self.deployment = Deployment.objects.create(
            client=client,
            environment_url="https://first.example.test",
            status=Deployment.Status.ACTIVE,
        )

        self.grant = DeploymentAccountGrant.objects.create(
            deployment=self.deployment,
            user=self.operator,
            can_request=True,
        )

        DeploymentAccountDiscoveryState.objects.create(
            deployment=self.deployment,
            environment_url=self.deployment.environment_url,
            installation_id="first-pos",
            last_started_at=timezone.now(),
        )

        token = encrypt_enrollment(
            self.deployment,
            {
                "installation": "first-pos",
                "mount": "/connect",
                "key_id": "read-key",
                "secret": "ab" * 32,
                "reset_key_id": "write-key",
                "reset_secret": "cd" * 32,
            },
        )

        self.credentials = (
            DeploymentConnectorCredentials.objects.create(
                deployment=self.deployment,
                encrypted_credentials=token,
            )
        )

        self.result = {
            "status": "found",
            "account": {
                "id": "42",
                "email": "admin@example.test",
            },
        }

        patcher = patch(
            "apps.systems.alternative_rotation.lookup_deployment_account",
            return_value=self.result,
        )

        self.lookup = patcher.start()
        self.addCleanup(patcher.stop)

        self.key = uuid4()

    def create(self, **overrides):
        values = {
            "requester": self.operator,
            "deployment_id": self.deployment.pk,
            "email": "admin@example.test",
            "password": self.password,
            "reason": "Scheduled rotation",
            "idempotency_key": self.key,
            "current_password": self.current_password,
        }

        values.update(overrides)

        return create_alternative_rotation(**values)

    def test_authorized_operation_creation(self):
        target, created = self.create()

        self.assertTrue(created)
        target.refresh_from_db()

        self.assertEqual(target.remote_id, "42")
        self.assertEqual(target.installation_id, "first-pos")
        self.assertEqual(target.requester_id, self.operator.pk)
        self.assertEqual(target.state, "queued")

        self.assertEqual(
            decrypt_rotation_password(target),
            self.password,
        )

        self.lookup.assert_called_once_with(
            self.deployment,
            "admin@example.test",
            alternative=True,
        )

    def test_idempotent_request_returns_original_operation(self):
        first, created = self.create()
        self.assertTrue(created)

        second, created = self.create()

        self.assertFalse(created)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(
            AlternativeRotationTarget.objects.count(), 1,
        )

    def test_idempotency_key_cannot_replace_password(self):
        self.create()

        with self.assertRaises(ValidationError):
            self.create(password="Different-Password!42")

        self.assertEqual(
            AlternativeRotationTarget.objects.count(), 1,
        )

    def test_idempotency_key_cannot_replace_reason(self):
        self.create()

        with self.assertRaises(ValidationError):
            self.create(reason="Different reason")

    def test_unauthorized_operator_rejected(self):
        with self.assertRaises(PermissionDenied):
            self.create(requester=self.outsider)

        self.lookup.assert_not_called()

    def test_incorrect_password_rejected(self):
        with self.assertRaises(PermissionDenied):
            self.create(current_password="incorrect-password")

        self.lookup.assert_not_called()

    def test_inactive_operator_rejected(self):
        self.operator.is_active = False
        self.operator.save(update_fields=["is_active"])

        with self.assertRaises(PermissionDenied):
            self.create()

        self.lookup.assert_not_called()

    def test_ineligible_administrator_rejected(self):
        self.lookup.return_value = {
            "status": "not_eligible",
        }

        with self.assertRaises(ValidationError):
            self.create()

        self.assertFalse(
            AlternativeRotationTarget.objects.exists(),
        )

    def test_mismatched_administrator_rejected(self):
        self.lookup.return_value = {
            "status": "found",
            "account": {
                "id": "42",
                "email": "different@example.test",
            },
        }

        with self.assertRaises(ValidationError):
            self.create()

    def test_revoked_connection_rejected(self):
        self.credentials.encrypted_credentials = ""
        self.credentials.save(
            update_fields=["encrypted_credentials"],
        )

        with self.assertRaises(ValidationError):
            self.create()

        self.lookup.assert_not_called()

    def test_failed_connection_rejected(self):
        self.credentials.check_failed = True
        self.credentials.save(update_fields=["check_failed"])

        with self.assertRaises(ValidationError):
            self.create()

        self.lookup.assert_not_called()

    def test_permission_revoked_during_lookup(self):
        def revoke(*args, **kwargs):
            self.grant.delete()
            return self.result

        self.lookup.side_effect = revoke

        with self.assertRaises(PermissionDenied):
            self.create()

        self.assertFalse(
            AlternativeRotationTarget.objects.exists(),
        )

    def test_connection_revoked_during_lookup(self):
        def revoke(*args, **kwargs):
            DeploymentConnectorCredentials.objects.filter(
                pk=self.credentials.pk,
            ).update(encrypted_credentials="")

            return self.result

        self.lookup.side_effect = revoke

        with self.assertRaises(ValidationError):
            self.create()

        self.assertFalse(
            AlternativeRotationTarget.objects.exists(),
        )

    def test_active_rotation_blocks_new_operation(self):
        self.create()

        with self.assertRaises(ValidationError):
            self.create(idempotency_key=uuid4())

        self.assertEqual(
            AlternativeRotationTarget.objects.count(), 1,
        )

    def test_shared_administrator_rejected(self):
        self.lookup.return_value = {
            "status": "found",
            "account": {
                "id": "42",
                "email": "codverts@gmail.com",
            },
        }

        with self.assertRaises(ValidationError):
            self.create(email="codverts@gmail.com")

        self.assertFalse(
            AlternativeRotationTarget.objects.exists(),
        )

    def legacy_account(self):
        from .account_management_models import ManagedDeploymentAccount

        return ManagedDeploymentAccount.objects.create(
            deployment=self.deployment,
            remote_id="shared-admin",
            display_name="Shared administrator",
            enabled=True,
            eligible_admin=True,
            protected=False,
            is_rotation_account=True,
            verified_at=timezone.now(),
        )

    def legacy_request(self):
        from .account_management_models import AdminResetRequest

        return AdminResetRequest.objects.create(
            account=self.legacy_account(),
            requester=self.operator,
            idempotency_key=uuid4(),
            reason="Legacy rotation fixture",
            status="authorized",
            decided_by=self.operator,
            decided_at=timezone.now(),
        )

    def test_undispatched_authorization_blocks_rotation(self):
        self.legacy_request()

        with self.assertRaises(ValidationError):
            self.create()

        self.assertFalse(
            AlternativeRotationTarget.objects.exists(),
        )

    def test_expired_undispatched_authorization_allows_rotation(self):
        from datetime import timedelta

        reset = self.legacy_request()
        reset.decided_at = timezone.now() - timedelta(hours=2)
        reset.save(update_fields=["decided_at"])

        target, created = self.create()

        self.assertTrue(created)

    def test_unresolved_legacy_dispatch_blocks_rotation(self):
        from .account_management_models import AdminResetDispatch

        AdminResetDispatch.objects.create(
            request=self.legacy_request(),
            installation_id="first-pos",
            environment_url=self.deployment.environment_url,
            remote_id="shared-admin",
            remote_status="needs_review",
        )

        with self.assertRaises(ValidationError):
            self.create()

    def test_completed_legacy_dispatch_allows_rotation(self):
        from .account_management_models import AdminResetDispatch

        AdminResetDispatch.objects.create(
            request=self.legacy_request(),
            installation_id="first-pos",
            environment_url=self.deployment.environment_url,
            remote_id="shared-admin",
            remote_status="password_changed",
        )

        target, created = self.create()

        self.assertTrue(created)

    def test_pending_staff_access_blocks_rotation(self):
        from .account_management_models import StaffAccessOperation

        StaffAccessOperation.objects.create(
            pk=uuid4(),
            account=self.legacy_account(),
            actor=self.operator,
            enabled=False,
            reason="Staff access fixture",
            environment_url=self.deployment.environment_url,
            installation_id="first-pos",
            remote_id="shared-admin",
            outcome="pending",
        )

        with self.assertRaises(ValidationError):
            self.create()

    def test_active_bulk_rotation_blocks_rotation(self):
        from .account_management_models import (
            BulkRotationRequest,
            BulkRotationTarget,
        )

        operation = BulkRotationRequest.objects.create(
            requester=self.operator,
            idempotency_key=uuid4(),
            reason="Bulk rotation fixture",
            targets=[],
            requires_approval=False,
        )

        BulkRotationTarget.objects.create(
            operation=operation,
            account=self.legacy_account(),
            origin=self.deployment.environment_url,
            installation="first-pos",
            encrypted_password="fixture",
            state="checking",
        )

        with self.assertRaises(ValidationError):
            self.create()

    def test_invalid_email_rejected_before_lookup(self):
        with self.assertRaises(ValidationError):
            self.create(email="invalid-email")

        self.lookup.assert_not_called()

    def test_invalid_lookup_response_rejected(self):
        self.lookup.return_value = None

        with self.assertRaises(ValidationError):
            self.create()

    def test_alternative_rotation_blocks_legacy_workflow(self):
        from django.db import transaction

        from .rotation_concurrency import (
            ensure_no_alternative_rotation,
            lock_rotation_deployments,
        )

        self.create()

        with transaction.atomic():
            lock_rotation_deployments([self.deployment.pk])

            with self.assertRaises(ValidationError):
                ensure_no_alternative_rotation(
                    [self.deployment.pk],
                )

    def test_concurrent_alternative_rotation_requests(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        from django.db import connections

        barrier = Barrier(2, timeout=15)

        def lookup(*args, **kwargs):
            barrier.wait()
            return {
                "status": "found",
                "account": {
                    "id": "42",
                    "email": "admin@example.test",
                },
            }

        def submit():
            try:
                target, created = self.create(
                    idempotency_key=uuid4(),
                )
                return "created" if created else "existing"
            except ValidationError as error:
                if "Another administrator rotation is unresolved" not in str(error.detail):
                    raise
                return "blocked"
            finally:
                connections.close_all()

        self.lookup.side_effect = lookup

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(submit)
            second = executor.submit(submit)

            outcomes = [
                first.result(timeout=45),
                second.result(timeout=45),
            ]

        self.assertCountEqual(
            outcomes,
            ["created", "blocked"],
        )

        self.assertEqual(
            AlternativeRotationTarget.objects.count(),
            1,
        )

    def test_concurrent_legacy_authorization_blocks_alternative(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        from django.db import connections, transaction

        from .rotation_concurrency import (
            lock_rotation_deployments,
        )

        lookup_started = Event()
        authorization_ready = Event()

        def lookup(*args, **kwargs):
            lookup_started.set()

            if not authorization_ready.wait(timeout=15):
                raise RuntimeError("Authorization fixture timed out.")

            return {
                "status": "found",
                "account": {
                    "id": "42",
                    "email": "admin@example.test",
                },
            }

        def authorize_legacy():
            try:
                if not lookup_started.wait(timeout=15):
                    raise RuntimeError("Lookup fixture timed out.")

                with transaction.atomic():
                    lock_rotation_deployments(
                        [self.deployment.pk],
                    )

                    self.legacy_request()
                    authorization_ready.set()

            finally:
                connections.close_all()

        self.lookup.side_effect = lookup

        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(authorize_legacy)

            with self.assertRaisesMessage(
                ValidationError,
                "An authorized administrator reset is awaiting dispatch.",
            ):
                self.create()

            future.result(timeout=30)

        self.assertFalse(
            AlternativeRotationTarget.objects.exists(),
        )

    def test_worker_executes_password_change(self):
        from .alternative_rotation_worker import process_next_target

        target, _ = self.create()

        with patch(
            "apps.systems.alternative_rotation_worker.alternative_reset_client",
        ) as factory:
            remote = factory.return_value
            remote.installation = "first-pos"
            remote.get_alternative_receipt.return_value = None
            remote.set_alternative_password.return_value = "password_changed"

            self.assertTrue(process_next_target())

            remote.set_alternative_password.assert_called_once_with(
                target.pk,
                target.remote_id,
                target.administrator_email,
                self.password,
            )

        target.refresh_from_db()

        self.assertEqual(target.state, "password_changed")
        self.assertIsNotNone(target.submitted_at)
        self.assertIsNotNone(target.completed_at)
        self.assertIsNone(target.lease_token)
        self.assertIsNone(target.next_attempt_at)

    def test_worker_reconciles_without_resubmission(self):
        from .account_discovery import DiscoveryError
        from .alternative_rotation_worker import process_next_target

        target, _ = self.create()

        with patch(
            "apps.systems.alternative_rotation_worker.alternative_reset_client",
        ) as factory:
            remote = factory.return_value
            remote.installation = "first-pos"
            remote.get_alternative_receipt.return_value = None
            remote.set_alternative_password.side_effect = DiscoveryError(
                "Simulated transport failure.",
            )

            process_next_target()

            target.refresh_from_db()

            self.assertEqual(target.state, "checking")
            self.assertIsNotNone(target.submitted_at)

            AlternativeRotationTarget.objects.filter(
                pk=target.pk,
            ).update(next_attempt_at=timezone.now())

            remote.get_alternative_receipt.return_value = "password_changed"

            process_next_target()

            self.assertEqual(
                remote.set_alternative_password.call_count, 1,
            )

        target.refresh_from_db()
        self.assertEqual(target.state, "password_changed")

    def test_worker_blocks_revoked_permission(self):
        from .alternative_rotation_worker import process_next_target

        target, _ = self.create()
        self.grant.delete()

        with patch(
            "apps.systems.alternative_rotation_worker.alternative_reset_client",
        ) as factory:
            remote = factory.return_value
            remote.installation = "first-pos"
            remote.get_alternative_receipt.return_value = None

            process_next_target()

            remote.set_alternative_password.assert_not_called()

        target.refresh_from_db()
        self.assertEqual(target.state, "unavailable")

    def test_worker_blocks_revoked_connection(self):
        from .alternative_rotation_worker import process_next_target

        target, _ = self.create()

        self.credentials.encrypted_credentials = ""
        self.credentials.save(update_fields=["encrypted_credentials"])

        with patch(
            "apps.systems.alternative_rotation_worker.alternative_reset_client",
        ) as factory:
            process_next_target()
            factory.assert_not_called()

        target.refresh_from_db()
        self.assertEqual(target.state, "unavailable")

    def test_worker_rejects_expired_authorization(self):
        from datetime import timedelta

        from .alternative_rotation_worker import process_next_target

        target, _ = self.create()

        AlternativeRotationTarget.objects.filter(
            pk=target.pk,
        ).update(
            authorized_at=timezone.now() - timedelta(hours=2),
        )

        with patch(
            "apps.systems.alternative_rotation_worker.alternative_reset_client",
        ) as factory:
            remote = factory.return_value
            remote.installation = "first-pos"
            remote.get_alternative_receipt.return_value = None

            process_next_target()

            remote.set_alternative_password.assert_not_called()

        target.refresh_from_db()
        self.assertEqual(target.state, "unavailable")

    def test_worker_rejects_unexpected_existing_receipt(self):
        from .alternative_rotation_worker import process_next_target

        target, _ = self.create()

        with patch(
            "apps.systems.alternative_rotation_worker.alternative_reset_client",
        ) as factory:
            remote = factory.return_value
            remote.installation = "first-pos"
            remote.get_alternative_receipt.return_value = "password_changed"

            process_next_target()

            remote.set_alternative_password.assert_not_called()

        target.refresh_from_db()
        self.assertEqual(target.state, "needs_review")

    def test_worker_returns_false_when_queue_is_empty(self):
        from .alternative_rotation_worker import process_next_target

        self.assertFalse(process_next_target())

    def test_worker_stale_lease_cannot_submit(self):
        from .alternative_rotation_worker import (
            claim_target,
            authorize_submission,
        )

        target, _ = self.create()
        claimed = claim_target()

        AlternativeRotationTarget.objects.filter(
            pk=target.pk,
        ).update(lease_token=uuid4())

        with self.assertRaisesMessage(
            ValidationError,
            "The execution claim is unavailable.",
        ):
            authorize_submission(
                claimed,
                self.credentials.encrypted_credentials,
            )

        target.refresh_from_db()
        self.assertIsNone(target.submitted_at)

    def test_worker_stale_lease_cannot_complete(self):
        from .alternative_rotation_worker import (
            claim_target,
            finish_target,
        )

        target, _ = self.create()
        claimed = claim_target()
        new_lease = uuid4()

        AlternativeRotationTarget.objects.filter(
            pk=target.pk,
        ).update(lease_token=new_lease)

        finish_target(claimed, "password_changed")

        target.refresh_from_db()

        self.assertEqual(target.state, "checking")
        self.assertEqual(target.lease_token, new_lease)
        self.assertIsNone(target.completed_at)

    def test_worker_missing_receipt_never_resubmits(self):
        from .alternative_rotation_worker import process_next_target

        target, _ = self.create()

        AlternativeRotationTarget.objects.filter(
            pk=target.pk,
        ).update(
            submitted_at=timezone.now(),
            state="checking",
        )

        with patch(
            "apps.systems.alternative_rotation_worker.alternative_reset_client",
        ) as factory:
            remote = factory.return_value
            remote.installation = "first-pos"
            remote.get_alternative_receipt.return_value = None

            process_next_target()

            remote.set_alternative_password.assert_not_called()

        target.refresh_from_db()
        self.assertEqual(target.state, "checking")

    def test_worker_rejects_changed_deployment_address(self):
        from .alternative_rotation_worker import process_next_target

        target, _ = self.create()

        self.deployment.environment_url = "https://changed.example.test"
        self.deployment.save(update_fields=["environment_url"])

        with patch(
            "apps.systems.alternative_rotation_worker.alternative_reset_client",
        ) as factory:
            process_next_target()
            factory.assert_not_called()

        target.refresh_from_db()
        self.assertEqual(target.state, "unavailable")

    def api_client(self, user):
        from rest_framework.test import APIClient

        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def api_create_url(self):
        from django.urls import reverse

        return reverse(
            "account-management-alternative-rotation",
            args=[self.deployment.pk],
        )

    def api_payload(self):
        return {
            "email": "admin@example.test",
            "new_password": self.password,
            "current_password": self.current_password,
            "reason": "Scheduled rotation",
            "idempotency_key": str(self.key),
        }

    def test_api_creates_rotation_without_exposing_password(self):
        client = self.api_client(self.operator)

        response = client.post(
            self.api_create_url(),
            self.api_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["state"], "queued")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertNotIn(self.password.encode(), response.content)
        self.assertNotIn(self.current_password.encode(), response.content)
        self.assertNotIn("encrypted_password", response.data)

    def test_api_idempotent_creation(self):
        client = self.api_client(self.operator)

        first = client.post(
            self.api_create_url(),
            self.api_payload(),
            format="json",
        )

        second = client.post(
            self.api_create_url(),
            self.api_payload(),
            format="json",
        )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["id"], second.data["id"])

    def test_api_rejects_unauthorized_operator(self):
        response = self.api_client(self.outsider).post(
            self.api_create_url(),
            self.api_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 404)
        self.lookup.assert_not_called()

    def test_api_rejects_incorrect_password(self):
        payload = self.api_payload()
        payload["current_password"] = "incorrect-password"

        response = self.api_client(self.operator).post(
            self.api_create_url(),
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.lookup.assert_not_called()

    def test_api_lists_own_rotations(self):
        from django.urls import reverse

        target, _ = self.create()

        response = self.api_client(self.operator).get(
            reverse("account-management-alternative-rotation-requests"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            str(response.data["results"][0]["id"]),
            str(target.pk),
        )

    def test_api_hides_operation_from_other_operator(self):
        from django.urls import reverse

        target, _ = self.create()

        DeploymentAccountGrant.objects.create(
            deployment=self.deployment,
            user=self.outsider,
            can_request=True,
        )

        response = self.api_client(self.outsider).get(
            reverse(
                "account-management-alternative-rotation-detail",
                args=[target.pk],
            ),
        )

        self.assertEqual(response.status_code, 404)

    def test_api_revoked_grant_hides_operation(self):
        from django.urls import reverse

        target, _ = self.create()
        self.grant.delete()

        response = self.api_client(self.operator).get(
            reverse(
                "account-management-alternative-rotation-detail",
                args=[target.pk],
            ),
        )

        self.assertEqual(response.status_code, 404)

    def test_manual_reconciliation_never_resubmits(self):
        from .alternative_rotation_worker import reconcile_uncertain_target

        target, _ = self.create()
        target.state = "needs_review"
        target.submitted_at = timezone.now()
        target.next_attempt_at = None

        target.save(update_fields=[
            "state", "submitted_at", "next_attempt_at",
        ])

        with patch(
            "apps.systems.alternative_rotation_worker.alternative_reset_client",
        ) as factory:
            remote = factory.return_value
            remote.installation = "first-pos"
            remote.get_alternative_receipt.return_value = "password_changed"

            result = reconcile_uncertain_target(target)

            self.assertEqual(result, "password_changed")
            remote.set_alternative_password.assert_not_called()

        target.refresh_from_db()
        self.assertIsNotNone(target.completed_at)

    def test_manual_reconciliation_rejects_unsubmitted_operation(self):
        from .alternative_rotation_worker import reconcile_uncertain_target

        target, _ = self.create()
        target.state = "needs_review"
        target.save(update_fields=["state"])

        with patch(
            "apps.systems.alternative_rotation_worker.alternative_reset_client",
        ) as factory:
            result = reconcile_uncertain_target(target)
            factory.assert_not_called()

        self.assertEqual(result, "needs_review")

    def bulk_payload(self):
        bulk_lookup = patch(
            "apps.systems.alternative_bulk_rotation.lookup_deployment_account",
            new=self.lookup,
        )
        bulk_lookup.start()
        self.addCleanup(bulk_lookup.stop)

        return {
            "deployments": [self.deployment.pk],
            "email": "admin@example.test",
            "current_password": self.current_password,
            "reason": "Scheduled bulk rotation",
            "idempotency_key": str(uuid4()),
        }

    def bulk_url(self):
        from django.urls import reverse

        return reverse(
            "account-management-alternative-bulk-rotation-requests",
        )

    def test_alternative_bulk_creation(self):
        from .alternative_rotation_secrets import decrypt_rotation_password

        response = self.api_client(self.operator).post(
            self.bulk_url(),
            self.bulk_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["target_count"], 1)

        target = AlternativeRotationTarget.objects.get()

        self.assertIsNotNone(target.bulk_operation_id)
        self.assertEqual(target.state, "queued")
        self.assertEqual(target.administrator_email, "admin@example.test")

        password = decrypt_rotation_password(target)

        self.assertGreaterEqual(len(password), 32)
        self.assertNotIn(password.encode(), response.content)

    def test_alternative_bulk_idempotency(self):
        client = self.api_client(self.operator)
        payload = self.bulk_payload()

        first = client.post(self.bulk_url(), payload, format="json")
        second = client.post(self.bulk_url(), payload, format="json")

        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(AlternativeRotationTarget.objects.count(), 1)

    def test_alternative_bulk_rejects_duplicate_deployments(self):
        payload = self.bulk_payload()
        payload["deployments"] *= 2

        response = self.api_client(self.operator).post(
            self.bulk_url(), payload, format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(AlternativeRotationTarget.objects.exists())

    def test_alternative_bulk_rejects_unauthorized_operator(self):
        response = self.api_client(self.outsider).post(
            self.bulk_url(),
            self.bulk_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.lookup.assert_not_called()

    def test_alternative_bulk_rejects_ineligible_account(self):
        from .account_management_models import BulkRotationRequest

        self.lookup.return_value = {"status": "not_eligible"}

        response = self.api_client(self.operator).post(
            self.bulk_url(),
            self.bulk_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(BulkRotationRequest.objects.exists())
        self.assertFalse(AlternativeRotationTarget.objects.exists())

    def test_alternative_bulk_conflicts_with_individual_rotation(self):
        self.create()

        response = self.api_client(self.operator).post(
            self.bulk_url(),
            self.bulk_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(AlternativeRotationTarget.objects.count(), 1)

    def test_alternative_bulk_hidden_from_shared_history(self):
        from django.urls import reverse

        client = self.api_client(self.operator)

        created = client.post(
            self.bulk_url(),
            self.bulk_payload(),
            format="json",
        )

        self.assertEqual(created.status_code, 201, created.data)

        response = client.get(
            reverse("account-management-bulk-rotation-requests"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

        response = client.get(
            reverse(
                "account-management-bulk-rotation-detail",
                args=[created.data["id"]],
            ),
        )

        self.assertEqual(response.status_code, 404)

    def test_alternative_bulk_uses_existing_worker(self):
        from .alternative_rotation_worker import process_next_target

        response = self.api_client(self.operator).post(
            self.bulk_url(),
            self.bulk_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)

        with patch(
            "apps.systems.alternative_rotation_worker.alternative_reset_client",
        ) as factory:
            remote = factory.return_value
            remote.installation = "first-pos"
            remote.get_alternative_receipt.return_value = None
            remote.set_alternative_password.return_value = "password_changed"

            self.assertTrue(process_next_target())
            remote.set_alternative_password.assert_called_once()

        target = AlternativeRotationTarget.objects.get()
        self.assertEqual(target.state, "password_changed")

    def second_bulk_deployment(self):
        deployment = Deployment.objects.create(
            client=self.deployment.client,
            environment_url="https://second.example.test",
            status=Deployment.Status.ACTIVE,
        )

        DeploymentAccountGrant.objects.create(
            deployment=deployment,
            user=self.operator,
            can_request=True,
        )

        DeploymentAccountDiscoveryState.objects.create(
            deployment=deployment,
            environment_url=deployment.environment_url,
            installation_id="second-pos",
            last_started_at=timezone.now(),
        )

        DeploymentConnectorCredentials.objects.create(
            deployment=deployment,
            encrypted_credentials=encrypt_enrollment(
                deployment,
                {
                    "installation": "second-pos",
                    "mount": "/connect",
                    "key_id": "read-key",
                    "secret": "ef" * 32,
                    "reset_key_id": "write-key",
                    "reset_secret": "12" * 32,
                },
            ),
        )

        return deployment

    def multi_bulk_payload(self):
        second = self.second_bulk_deployment()
        payload = self.bulk_payload()
        payload["deployments"].append(second.pk)
        return second, payload

    def test_bulk_multiple_deployments_have_distinct_passwords(self):
        second, payload = self.multi_bulk_payload()

        response = self.api_client(self.operator).post(
            self.bulk_url(), payload, format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["target_count"], 2)

        targets = list(
            AlternativeRotationTarget.objects.order_by("deployment_id"),
        )

        self.assertEqual(len(targets), 2)

        self.assertCountEqual(
            [target.deployment_id for target in targets],
            [self.deployment.pk, second.pk],
        )

        self.assertCountEqual(
            [target.installation_id for target in targets],
            ["first-pos", "second-pos"],
        )

        self.assertNotEqual(
            decrypt_rotation_password(targets[0]),
            decrypt_rotation_password(targets[1]),
        )

        self.assertEqual(
            targets[0].bulk_operation_id,
            targets[1].bulk_operation_id,
        )

    def test_bulk_ineligible_deployment_rejects_entire_batch(self):
        from .account_management_models import BulkRotationRequest

        second, payload = self.multi_bulk_payload()

        def lookup(deployment, *args, **kwargs):
            if deployment.pk == second.pk:
                return {"status": "not_eligible"}
            return self.result

        self.lookup.side_effect = lookup

        response = self.api_client(self.operator).post(
            self.bulk_url(), payload, format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.lookup.call_count, 2)
        self.assertFalse(BulkRotationRequest.objects.exists())
        self.assertFalse(AlternativeRotationTarget.objects.exists())

    def test_bulk_revoked_permission_rejects_entire_batch(self):
        from .account_management_models import BulkRotationRequest

        second, payload = self.multi_bulk_payload()

        def lookup(deployment, *args, **kwargs):
            if deployment.pk == second.pk:
                DeploymentAccountGrant.objects.filter(
                    deployment=second,
                    user=self.operator,
                ).delete()

            return self.result

        self.lookup.side_effect = lookup

        response = self.api_client(self.operator).post(
            self.bulk_url(), payload, format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(BulkRotationRequest.objects.exists())
        self.assertFalse(AlternativeRotationTarget.objects.exists())

    def test_bulk_encryption_failure_rolls_back_entire_batch(self):
        from apps.projects.vault import SecretsUnavailable
        from .account_management_models import BulkRotationRequest
        from .alternative_rotation_secrets import encrypt_rotation_password

        second, payload = self.multi_bulk_payload()

        def encrypt(target, password):
            if target.deployment_id == second.pk:
                raise SecretsUnavailable()

            return encrypt_rotation_password(target, password)

        with patch(
            "apps.systems.alternative_bulk_rotation.encrypt_rotation_password",
            side_effect=encrypt,
        ) as encryption:
            response = self.api_client(self.operator).post(
                self.bulk_url(), payload, format="json",
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(encryption.call_count, 2)
        self.assertFalse(BulkRotationRequest.objects.exists())
        self.assertFalse(AlternativeRotationTarget.objects.exists())

    def test_bulk_rejects_shared_operation_key(self):
        from .account_management_models import BulkRotationRequest

        payload = self.bulk_payload()

        BulkRotationRequest.objects.create(
            requester=self.operator,
            idempotency_key=payload["idempotency_key"],
            reason=payload["reason"],
            targets=[{"deployment": self.deployment.pk}],
            requires_approval=False,
        )

        response = self.api_client(self.operator).post(
            self.bulk_url(), payload, format="json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertFalse(AlternativeRotationTarget.objects.exists())
        self.lookup.assert_not_called()

    def test_bulk_detail_excludes_revoked_deployment(self):
        from django.urls import reverse

        second, payload = self.multi_bulk_payload()
        client = self.api_client(self.operator)

        created = client.post(
            self.bulk_url(), payload, format="json",
        )

        self.assertEqual(created.status_code, 201, created.data)

        url = reverse(
            "account-management-alternative-bulk-rotation-detail",
            args=[created.data["id"]],
        )

        response = client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 2)

        DeploymentAccountGrant.objects.filter(
            deployment=second,
            user=self.operator,
        ).delete()

        response = client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(
            response.data["results"][0]["deployment"],
            self.deployment.pk,
        )

        self.grant.delete()

        self.assertEqual(client.get(url).status_code, 404)

    def test_bulk_mixed_execution_outcomes(self):
        from .alternative_rotation_worker import process_next_target

        second, payload = self.multi_bulk_payload()

        response = self.api_client(self.operator).post(
            self.bulk_url(), payload, format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)

        def client_for(deployment):
            from unittest.mock import Mock

            remote = Mock()
            remote.get_alternative_receipt.return_value = None

            if deployment.pk == second.pk:
                remote.installation = "second-pos"
                remote.set_alternative_password.return_value = (
                    "password_rejected"
                )
            else:
                remote.installation = "first-pos"
                remote.set_alternative_password.return_value = (
                    "password_changed"
                )

            return remote

        with patch(
            "apps.systems.alternative_rotation_worker.alternative_reset_client",
            side_effect=client_for,
        ):
            self.assertTrue(process_next_target())
            self.assertTrue(process_next_target())
            self.assertFalse(process_next_target())

        self.assertEqual(
            AlternativeRotationTarget.objects.get(
                deployment=self.deployment,
            ).state,
            "password_changed",
        )

        self.assertEqual(
            AlternativeRotationTarget.objects.get(
                deployment=second,
            ).state,
            "failed",
        )

    def test_concurrent_overlapping_bulk_batches(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connections

        from .alternative_bulk_rotation import (
            create_alternative_bulk_rotation,
        )
        from .account_management_models import BulkRotationRequest

        second, payload = self.multi_bulk_payload()
        barrier = Barrier(2, timeout=30)

        def lookup(deployment, *args, **kwargs):
            if deployment.pk == self.deployment.pk:
                barrier.wait()

            return self.result

        self.lookup.side_effect = lookup

        def submit(ids):
            try:
                operation, created = create_alternative_bulk_rotation(
                    requester=self.operator,
                    deployments=ids,
                    email="admin@example.test",
                    reason="Concurrent bulk rotation",
                    idempotency_key=uuid4(),
                    current_password=self.current_password,
                )

                return "created" if created else "existing"

            except ValidationError as error:
                if "unresolved rotation" not in str(error.detail):
                    raise

                return "blocked"

            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(
                submit, [self.deployment.pk, second.pk],
            )

            other = executor.submit(
                submit, [second.pk, self.deployment.pk],
            )

            outcomes = [
                first.result(timeout=60),
                other.result(timeout=60),
            ]

        self.assertCountEqual(outcomes, ["created", "blocked"])
        self.assertEqual(BulkRotationRequest.objects.count(), 1)
        self.assertEqual(AlternativeRotationTarget.objects.count(), 2)
