from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework.exceptions import ValidationError

from apps.audit.models import AuditLog
from apps.clients.models import Client

from .account_management_models import (
    BulkRotationRequest,
    BulkRotationTarget,
    DeploymentAccountDiscoveryState,
    DeploymentAccountGrant,
    DeploymentConnectorCredentials,
    ManagedDeploymentAccount,
)
from .bulk_rotation_secrets import (
    encrypt_bulk_password,
    decrypt_bulk_password,
)
from .models import Deployment


@override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key())
class PasswordVaultTests(APITestCase):
    PASSWORD = "Fixture-rotation-password-Aa1!"
    OPS_PASSWORD = "fixture-operator-password"

    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects

        cls.admin = users.create_superuser(
            email="vault-admin@example.test",
            password=cls.OPS_PASSWORD,
        )

        cls.operator = users.create_user(
            email="vault-operator@example.test",
            password=cls.OPS_PASSWORD,
        )

        cls.deployment = Deployment.objects.create(
            client=Client.objects.create(name="Vault test system"),
            environment_url="https://vault.example.test",
            status=Deployment.Status.ACTIVE,
        )

        cls.account = ManagedDeploymentAccount.objects.create(
            deployment=cls.deployment,
            remote_id="administrator-1",
            display_name="Administrator",
            enabled=True,
            eligible_admin=True,
            protected=False,
            is_rotation_account=True,
            verified_at=timezone.now(),
        )

        DeploymentAccountGrant.objects.create(
            deployment=cls.deployment,
            user=cls.operator,
            can_request=True,
        )

        DeploymentAccountDiscoveryState.objects.create(
            deployment=cls.deployment,
            environment_url=cls.deployment.environment_url,
            installation_id="vault-installation",
            last_started_at=timezone.now(),
        )

        DeploymentConnectorCredentials.objects.create(
            deployment=cls.deployment,
            encrypted_credentials="mock-connector-credentials",
            check_failed=False,
        )

        cls.operation = BulkRotationRequest.objects.create(
            requester=cls.operator,
            idempotency_key=uuid4(),
            reason="Vault security test",
            requires_approval=False,
            targets=[{
                "deployment": cls.deployment.pk,
                "account": cls.account.pk,
                "environment": cls.deployment.environment,
                "origin": cls.deployment.environment_url,
                "installation": "vault-installation",
            }],
        )

        cls.target = BulkRotationTarget(
            operation=cls.operation,
            account=cls.account,
            origin=cls.deployment.environment_url,
            installation="vault-installation",
            remote_id=cls.account.remote_id,
            state=BulkRotationTarget.State.CHANGED,
        )

        cls.target.encrypted_password = encrypt_bulk_password(
            cls.target, cls.PASSWORD,
        )
        cls.target.save()

    def setUp(self):
        from rest_framework_simplejwt.tokens import AccessToken

        self.access_token = str(AccessToken.for_user(self.admin))
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {self.access_token}",
        )

        self.unlock_url = reverse(
            "account-management-unlock-password-vault",
        )
        self.lock_url = reverse(
            "account-management-lock-password-vault",
        )

        unlocked = self.client.post(
            self.unlock_url,
            {"current_password": self.OPS_PASSWORD},
            format="json",
        )
        self.assertEqual(unlocked.status_code, 200, unlocked.data)
        self.unlock_token = unlocked.data["token"]

        self.list_url = reverse(
            "account-management-password-vault",
        )
        self.reveal_url = reverse(
            "account-management-reveal-vault-password",
        )

        self.payload = {
            "account": self.account.pk,
            "source": "shared-bulk",
            "operation_id": str(self.target.pk),
            "unlock_token": self.unlock_token,
        }

        lookup = patch(
            "apps.systems.account_email_lookup.lookup_deployment_account",
            return_value={
                "status": "found",
                "account": {
                    "id": self.account.remote_id,
                    "email": "codverts@gmail.com",
                },
            },
        )

        self.lookup = lookup.start()
        self.addCleanup(lookup.stop)

    def reveal(self, **changes):
        return self.client.post(
            self.reveal_url,
            {**self.payload, **changes},
            format="json",
        )

    def test_logout_revokes_vault_session(self):
        revoke_url = reverse(
            "account-management-revoke-password-vault",
        )

        response = self.client.post(revoke_url, {}, format="json")

        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.reveal().status_code, 403)
        self.lookup.assert_not_called()

    def test_revoked_session_cannot_unlock_again(self):
        revoke_url = reverse(
            "account-management-revoke-password-vault",
        )

        self.assertEqual(
            self.client.post(revoke_url, {}, format="json").status_code,
            204,
        )

        response = self.client.post(
            self.unlock_url,
            {"current_password": self.OPS_PASSWORD},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.lookup.assert_not_called()

    def test_manual_lock_allows_reunlock(self):
        self.assertEqual(
            self.client.post(self.lock_url, {}, format="json").status_code,
            204,
        )

        response = self.client.post(
            self.unlock_url,
            {"current_password": self.OPS_PASSWORD},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response.data["token"], self.unlock_token)

    def test_manual_lock_cannot_remove_revocation(self):
        revoke_url = reverse(
            "account-management-revoke-password-vault",
        )

        self.assertEqual(
            self.client.post(revoke_url, {}, format="json").status_code,
            204,
        )

        self.assertEqual(
            self.client.post(self.lock_url, {}, format="json").status_code,
            204,
        )

        response = self.client.post(
            self.unlock_url,
            {"current_password": self.OPS_PASSWORD},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_new_login_can_unlock_after_revocation(self):
        from rest_framework_simplejwt.tokens import AccessToken

        revoke_url = reverse(
            "account-management-revoke-password-vault",
        )

        self.assertEqual(
            self.client.post(revoke_url, {}, format="json").status_code,
            204,
        )

        access = str(AccessToken.for_user(self.admin))

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {access}",
        )

        response = self.client.post(
            self.unlock_url,
            {"current_password": self.OPS_PASSWORD},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.reveal().status_code, 403)

    def test_expired_unlock_cannot_reveal_password(self):
        from datetime import timedelta
        from .account_management_models import PasswordVaultSession

        PasswordVaultSession.objects.filter(user=self.admin).update(
            expires_at=timezone.now() - timedelta(seconds=1),
        )

        self.assertEqual(self.reveal().status_code, 403)
        self.lookup.assert_not_called()

    def test_locked_vault_rejects_previous_token(self):
        response = self.client.post(self.lock_url, {}, format="json")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.reveal().status_code, 403)
        self.lookup.assert_not_called()

    def test_unlock_token_cannot_be_used_in_another_session(self):
        from rest_framework_simplejwt.tokens import AccessToken

        another_token = str(AccessToken.for_user(self.admin))
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {another_token}",
        )

        self.assertEqual(self.reveal().status_code, 403)
        self.lookup.assert_not_called()

    def test_invalid_unlock_token_is_rejected(self):
        response = self.reveal(unlock_token="invalid-token")
        self.assertEqual(response.status_code, 403)
        self.lookup.assert_not_called()

    def test_vault_list_never_exposes_password(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertNotIn(self.PASSWORD, str(response.data))
        self.assertNotIn("encrypted_password", str(response.data))
        self.lookup.assert_not_called()

    def test_authorized_retrieval_is_audited(self):
        response = self.reveal()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["password"], self.PASSWORD)
        self.assertIn("no-store", response["Cache-Control"])
        self.lookup.assert_called_once()

        audit = AuditLog.objects.filter(
            actor=self.admin,
            object_repr="Administrator vault password retrieved",
        ).latest("pk")

        self.assertNotIn(self.PASSWORD, str(audit.changes))

    def test_scoped_operator_cannot_access_unified_vault(self):
        self.client.force_authenticate(self.operator)

        self.assertEqual(
            self.client.get(self.list_url).status_code, 403,
        )
        self.assertEqual(self.reveal().status_code, 403)
        self.lookup.assert_not_called()

    def test_scoped_operator_with_vault_permissions_is_denied(self):
        from rest_framework_simplejwt.tokens import AccessToken
        from .account_test_helpers import grant_account_permissions

        grant_account_permissions(
            self.operator,
            "view_vault",
            "reveal_passwords",
        )

        access_token = str(AccessToken.for_user(self.operator))

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {access_token}",
        )

        self.assertEqual(
            self.client.get(self.list_url).status_code,
            403,
        )

        response = self.client.post(
            self.unlock_url,
            {"current_password": self.OPS_PASSWORD},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.reveal().status_code, 403)
        self.lookup.assert_not_called()

    def test_reunlock_invalidates_previous_unlock_token(self):
        response = self.client.post(
            self.unlock_url,
            {"current_password": self.OPS_PASSWORD},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response.data["token"], self.unlock_token)
        self.assertEqual(self.reveal().status_code, 403)
        self.lookup.assert_not_called()

        response = self.reveal(unlock_token=response.data["token"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["password"], self.PASSWORD)

    def test_incorrect_ops_password_is_rejected(self):
        response = self.client.post(
            self.unlock_url,
            {"current_password": "incorrect-password"},
            format="json",
        )

        self.assertIn(response.status_code, (400, 403))
        self.assertNotIn(self.PASSWORD, str(response.data))
        self.lookup.assert_not_called()

    def test_remote_identity_mismatch_is_rejected(self):
        self.lookup.return_value = {
            "status": "found",
            "account": {
                "id": "different-administrator",
                "email": "codverts@gmail.com",
            },
        }

        response = self.reveal()
        self.assertEqual(response.status_code, 400)
        self.assertNotIn(self.PASSWORD, str(response.data))

    def test_disconnected_connector_is_rejected(self):
        DeploymentConnectorCredentials.objects.filter(
            deployment=self.deployment,
        ).update(check_failed=True)

        self.assertEqual(self.reveal().status_code, 400)
        self.lookup.assert_not_called()

        response = self.client.get(self.list_url)
        self.assertEqual(response.data["results"], [])

    def test_protected_account_is_rejected(self):
        ManagedDeploymentAccount.objects.filter(
            pk=self.account.pk,
        ).update(protected=True)

        self.assertEqual(self.reveal().status_code, 400)
        self.lookup.assert_not_called()

    def test_newer_pending_rotation_blocks_old_password(self):
        newer = BulkRotationRequest.objects.create(
            requester=self.operator,
            idempotency_key=uuid4(),
            reason="Newer password operation",
            targets=self.operation.targets,
            requires_approval=False,
        )

        BulkRotationTarget.objects.create(
            operation=newer,
            account=self.account,
            origin=self.target.origin,
            installation=self.target.installation,
            remote_id=self.target.remote_id,
            encrypted_password="pending-fixture",
            state=BulkRotationTarget.State.QUEUED,
        )

        self.assertEqual(self.reveal().status_code, 400)
        self.lookup.assert_not_called()

    def test_ciphertext_cannot_be_reused_for_another_target(self):
        other = BulkRotationTarget(
            operation=self.operation,
            account=self.account,
            origin=self.target.origin,
            installation=self.target.installation,
            remote_id=self.target.remote_id,
            encrypted_password=self.target.encrypted_password,
        )

        with self.assertRaises(ValidationError):
            decrypt_bulk_password(other)

    def test_historical_unbound_password_is_rejected(self):
        BulkRotationTarget.objects.filter(
            pk=self.target.pk,
        ).update(remote_id="")

        self.assertEqual(self.reveal().status_code, 400)
        self.lookup.assert_not_called()

    def create_individual_rotation(self):
        from .account_management_models import (
            AdminResetRequest,
            AdminResetDispatch,
        )
        from .shared_rotation_secrets import encrypt_dispatch_password

        request = AdminResetRequest.objects.create(
            account=self.account,
            requester=self.operator,
            idempotency_key=uuid4(),
            reason="Individual vault test",
            status=AdminResetRequest.Status.AUTHORIZED,
        )

        dispatch = AdminResetDispatch(
            request=request,
            installation_id=self.target.installation,
            environment_url=self.target.origin,
            remote_id=self.account.remote_id,
            remote_status="password_changed",
        )

        dispatch.encrypted_password = encrypt_dispatch_password(
            dispatch, self.PASSWORD,
        )
        dispatch.save()

        return dispatch

    def create_alternative_rotation(self, remote_id="alternative-1"):
        from .account_management_models import AlternativeRotationTarget
        from .alternative_rotation_secrets import encrypt_rotation_password

        target = AlternativeRotationTarget(
            deployment=self.deployment,
            requester=self.operator,
            idempotency_key=uuid4(),
            installation_id=self.target.installation,
            environment_url=self.target.origin,
            remote_id=remote_id,
            administrator_email="alternative@example.test",
            authorized_at=timezone.now(),
            reason="Alternative vault test",
            state=AlternativeRotationTarget.State.CHANGED,
            completed_at=timezone.now(),
        )

        target.encrypted_password = encrypt_rotation_password(
            target, self.PASSWORD,
        )
        target.save()

        return target

    def test_shared_individual_password_retrieval(self):
        dispatch = self.create_individual_rotation()

        response = self.reveal(
            source="shared-individual",
            operation_id=str(dispatch.request_id),
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["password"], self.PASSWORD)
        self.assertIn("no-store", response["Cache-Control"])

    def test_individual_rotation_supersedes_bulk_password(self):
        self.create_individual_rotation()

        self.assertEqual(self.reveal().status_code, 400)

    def test_unconfirmed_individual_password_is_rejected(self):
        dispatch = self.create_individual_rotation()
        dispatch.remote_status = "direct_pending"
        dispatch.save(update_fields=["remote_status"])

        response = self.reveal(
            source="shared-individual",
            operation_id=str(dispatch.request_id),
        )

        self.assertEqual(response.status_code, 400)
        self.lookup.assert_not_called()

    def test_alternative_password_retrieval(self):
        target = self.create_alternative_rotation()

        self.lookup.return_value = {
            "status": "found",
            "account": {
                "id": target.remote_id,
                "email": target.administrator_email,
            },
        }

        response = self.reveal(
            account=None,
            source="alternative",
            operation_id=str(target.pk),
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["password"], self.PASSWORD)
        self.assertIn("no-store", response["Cache-Control"])

        self.lookup.assert_called_once()

        self.assertTrue(
            self.lookup.call_args.kwargs["alternative"]
        )

        self.assertTrue(AuditLog.objects.filter(
            actor=self.admin,
            object_repr="Administrator vault password retrieved",
            object_id=str(target.pk),
        ).exists())

    def test_alternative_identity_mismatch_is_rejected(self):
        target = self.create_alternative_rotation()

        response = self.reveal(
            account=None,
            source="alternative",
            operation_id=str(target.pk),
        )

        self.assertEqual(response.status_code, 400)
        self.assertNotIn(self.PASSWORD, str(response.data))

    def test_alternative_rotation_supersedes_shared_password(self):
        self.create_alternative_rotation(
            remote_id=self.account.remote_id,
        )

        self.assertEqual(self.reveal().status_code, 400)

    def test_vault_lists_shared_and_alternative_accounts(self):
        self.create_alternative_rotation()

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 2)

        self.assertEqual(
            {record["source"] for record in response.data["results"]},
            {"shared-bulk", "alternative"},
        )

        self.assertNotIn(self.PASSWORD, str(response.data))
        self.lookup.assert_not_called()

    def test_connector_credentials_changed_during_lookup(self):
        result = self.lookup.return_value

        def changed_connector(*args, **kwargs):
            DeploymentConnectorCredentials.objects.filter(
                deployment=self.deployment,
            ).update(encrypted_credentials="replacement-credentials")

            return result

        self.lookup.side_effect = changed_connector

        response = self.reveal()

        self.assertEqual(response.status_code, 400)
        self.assertNotIn(self.PASSWORD, str(response.data))

        self.assertFalse(AuditLog.objects.filter(
            object_repr="Administrator vault password retrieved",
        ).exists())

    def test_connector_changed_after_live_verification(self):
        from .password_vault import verify_live_vault_identity

        def changed_after_verification(*args, **kwargs):
            snapshot = verify_live_vault_identity(*args, **kwargs)

            DeploymentConnectorCredentials.objects.filter(
                deployment=self.deployment,
            ).update(encrypted_credentials="replacement-credentials")

            return snapshot

        with patch(
            "apps.systems.password_vault.verify_live_vault_identity",
            side_effect=changed_after_verification,
        ):
            response = self.reveal()

        self.assertEqual(response.status_code, 400)
        self.assertNotIn(self.PASSWORD, str(response.data))

    def test_connector_installation_changed_during_lookup(self):
        result = self.lookup.return_value

        def changed_installation(*args, **kwargs):
            DeploymentAccountDiscoveryState.objects.filter(
                deployment=self.deployment,
            ).update(installation_id="replacement-installation")

            return result

        self.lookup.side_effect = changed_installation

        response = self.reveal()

        self.assertEqual(response.status_code, 400)
        self.assertNotIn(self.PASSWORD, str(response.data))
