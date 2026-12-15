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
