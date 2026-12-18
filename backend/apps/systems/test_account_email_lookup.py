from unittest.mock import patch

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.clients.models import Client

from .account_connector_credentials import encrypt_enrollment
from .account_discovery import DiscoveryError
from .account_management_models import (
    AdminResetRequest,
    DeploymentAccountDiscoveryState,
    DeploymentAccountGrant,
    DeploymentConnectorCredentials,
    ManagedDeploymentAccount,
)
from .models import Deployment


@override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key())
class AccountEmailLookupAPITests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects

        cls.operator = users.create_user(
            email="operator@example.test",
            password="fixture-password",
        )

        cls.approver = users.create_user(
            email="approver@example.test",
            password="fixture-password",
        )

        cls.outsider = users.create_user(
            email="outsider@example.test",
            password="fixture-password",
        )

        from .account_test_helpers import grant_account_permissions

        grant_account_permissions(cls.operator, "verify_accounts")
        grant_account_permissions(cls.approver, "verify_accounts")
        grant_account_permissions(cls.outsider, "verify_accounts")

        client = Client.objects.create(name="Lookup fixture")

        cls.deployment = Deployment.objects.create(
            client=client,
            environment_url="https://first.example.test",
            status=Deployment.Status.ACTIVE,
        )

        cls.other = Deployment.objects.create(
            client=client,
            environment_url="https://second.example.test",
            status=Deployment.Status.ACTIVE,
        )

        DeploymentAccountGrant.objects.create(
            deployment=cls.deployment,
            user=cls.operator,
            can_request=True,
        )

        DeploymentAccountGrant.objects.create(
            deployment=cls.deployment,
            user=cls.approver,
            can_approve=True,
        )

        DeploymentAccountDiscoveryState.objects.create(
            deployment=cls.deployment,
            environment_url=cls.deployment.environment_url,
            installation_id="first-pos",
            last_started_at=timezone.now(),
        )

        token = encrypt_enrollment(
            cls.deployment,
            {
                "installation": "first-pos",
                "mount": "/connect",
                "key_id": "read-key",
                "secret": "ab" * 32,
            },
        )

        DeploymentConnectorCredentials.objects.create(
            deployment=cls.deployment,
            encrypted_credentials=token,
        )

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

        self.client.force_authenticate(self.operator)

        self.url = reverse(
            "account-management-lookup-account",
            args=[self.deployment.pk],
        )

        self.result = {
            "status": "found",
            "account": {
                "id": "42",
                "email": "admin@example.test",
            },
        }

        patcher = patch(
            "apps.systems.account_email_lookup.DiscoveryClient",
        )

        self.connector = patcher.start()
        self.addCleanup(patcher.stop)

        self.remote = self.connector.return_value
        self.remote.lookup_account.return_value = self.result

    def lookup(self, email="admin@example.test", url=None):
        return self.client.post(
            url or self.url,
            {"email": email},
            format="json",
        )

    def test_authorized_lookup_uses_correct_credentials(self):
        response = self.lookup(" ADMIN@EXAMPLE.TEST ")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {
            "deployment_id": self.deployment.pk,
            **self.result,
        })

        self.connector.assert_called_once_with(
            self.deployment.environment_url,
            "/connect",
            "first-pos",
            "read-key",
            "ab" * 32,
        )

        self.remote.lookup_account.assert_called_once_with(
            "admin@example.test",
        )

        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_unauthenticated_lookup(self):
        self.client.force_authenticate(user=None)

        self.assertEqual(self.lookup().status_code, 401)
        self.connector.assert_not_called()

    def test_outsider_cannot_lookup(self):
        self.client.force_authenticate(self.outsider)

        self.assertEqual(self.lookup().status_code, 404)
        self.connector.assert_not_called()

    def test_approval_only_operator_cannot_lookup(self):
        self.client.force_authenticate(self.approver)

        self.assertEqual(self.lookup().status_code, 404)
        self.connector.assert_not_called()

    def test_cross_deployment_lookup_is_blocked(self):
        url = reverse(
            "account-management-lookup-account",
            args=[self.other.pk],
        )

        self.assertEqual(self.lookup(url=url).status_code, 404)
        self.connector.assert_not_called()

    def test_invalid_email_is_rejected(self):
        for email in ("", "invalid-email", None, "a" * 255):
            with self.subTest(email=email):
                self.assertEqual(
                    self.lookup(email).status_code,
                    400,
                )

        self.connector.assert_not_called()

    def test_missing_credentials(self):
        DeploymentConnectorCredentials.objects.filter(
            deployment=self.deployment,
        ).delete()

        response = self.lookup()

        self.assertEqual(response.data["status"], "not_configured")
        self.connector.assert_not_called()

    def test_revoked_connection(self):
        DeploymentConnectorCredentials.objects.filter(
            deployment=self.deployment,
        ).update(encrypted_credentials="")

        response = self.lookup()

        self.assertEqual(response.data["status"], "not_configured")
        self.connector.assert_not_called()

    def test_legacy_connector(self):
        self.remote.lookup_account.return_value = {
            "status": "unsupported",
        }

        self.assertEqual(
            self.lookup().data["status"],
            "unsupported",
        )

    def test_connector_failure_returns_safe_response(self):
        self.remote.lookup_account.side_effect = DiscoveryError(
            "Internal connector diagnostic",
        )

        response = self.lookup()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "unavailable")
        self.assertNotIn(
            "Internal connector diagnostic",
            str(response.data),
        )

    def test_connection_revoked_during_lookup(self):
        def revoke(email):
            DeploymentConnectorCredentials.objects.filter(
                deployment=self.deployment,
            ).update(encrypted_credentials="")

            return self.result

        self.remote.lookup_account.side_effect = revoke

        response = self.lookup()

        self.assertEqual(response.data["status"], "unavailable")
        self.assertNotIn("account", response.data)

    def test_permission_revoked_during_lookup(self):
        def revoke(email):
            DeploymentAccountGrant.objects.filter(
                deployment=self.deployment,
                user=self.operator,
            ).delete()

            return self.result

        self.remote.lookup_account.side_effect = revoke

        self.assertEqual(self.lookup().status_code, 404)

    def test_lookup_does_not_create_reset_or_account_records(self):
        accounts_before = ManagedDeploymentAccount.objects.count()
        resets_before = AdminResetRequest.objects.count()

        self.assertEqual(self.lookup().status_code, 200)

        self.assertEqual(
            ManagedDeploymentAccount.objects.count(),
            accounts_before,
        )

        self.assertEqual(
            AdminResetRequest.objects.count(),
            resets_before,
        )

    def test_lookup_rate_limit(self):
        for _ in range(60):
            self.assertEqual(self.lookup().status_code, 200)

        self.assertEqual(self.lookup().status_code, 429)

        self.assertEqual(
            self.remote.lookup_account.call_count,
            60,
        )

    def test_inactive_deployment_blocks_lookup(self):
        inactive_status = next(
            value for value in Deployment.Status.values
            if value != Deployment.Status.ACTIVE
        )

        Deployment.objects.filter(
            pk=self.deployment.pk,
        ).update(status=inactive_status)

        response = self.lookup()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "unavailable")
        self.connector.assert_not_called()

    def test_installation_changed_during_lookup(self):
        def change_installation(email):
            DeploymentAccountDiscoveryState.objects.filter(
                deployment=self.deployment,
            ).update(installation_id="different-pos")

            return self.result

        self.remote.lookup_account.side_effect = change_installation

        response = self.lookup()

        self.assertEqual(response.data["status"], "unavailable")
        self.assertNotIn("account", response.data)

    def test_deployment_url_changed_during_lookup(self):
        def change_url(email):
            Deployment.objects.filter(
                pk=self.deployment.pk,
            ).update(
                environment_url="https://changed.example.test",
            )

            return self.result

        self.remote.lookup_account.side_effect = change_url

        response = self.lookup()

        self.assertEqual(response.data["status"], "unavailable")
        self.assertNotIn("account", response.data)

    def test_operator_disabled_during_lookup(self):
        def disable_operator(email):
            get_user_model().objects.filter(
                pk=self.operator.pk,
            ).update(is_active=False)

            return self.result

        self.remote.lookup_account.side_effect = disable_operator

        response = self.lookup()

        self.assertEqual(response.status_code, 403)
        self.assertNotIn("account", response.data)

    def test_corrupted_credentials_are_rejected(self):
        DeploymentConnectorCredentials.objects.filter(
            deployment=self.deployment,
        ).update(encrypted_credentials="invalid-ciphertext")

        response = self.lookup()

        self.assertEqual(response.data["status"], "unavailable")
        self.connector.assert_not_called()

    def test_mismatched_installation_binding(self):
        DeploymentAccountDiscoveryState.objects.filter(
            deployment=self.deployment,
        ).update(installation_id="wrong-installation")

        response = self.lookup()

        self.assertEqual(response.data["status"], "unavailable")
        self.connector.assert_not_called()


class AlternativeAccountLookupAPITests(AccountEmailLookupAPITests):
    def setUp(self):
        super().setUp()

        self.url = reverse(
            "account-management-lookup-alternative-account",
            args=[self.deployment.pk],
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

        DeploymentConnectorCredentials.objects.filter(
            deployment=self.deployment,
        ).update(encrypted_credentials=token)

        self.remote.lookup_alternative_account = (
            self.remote.lookup_account
        )

    def test_authorized_lookup_uses_correct_credentials(self):
        from unittest.mock import call

        response = self.lookup(" ADMIN@EXAMPLE.TEST ")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {
            "deployment_id": self.deployment.pk,
            **self.result,
        })

        self.assertEqual(self.connector.call_args_list, [
            call(
                self.deployment.environment_url,
                "/connect",
                "first-pos",
                "write-key",
                "cd" * 32,
            ),
            call(
                self.deployment.environment_url,
                "/connect",
                "first-pos",
                "read-key",
                "ab" * 32,
            ),
        ])

        self.remote.lookup_alternative_account.assert_called_once_with(
            "admin@example.test",
        )

        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_cross_deployment_lookup_is_blocked(self):
        url = reverse(
            "account-management-lookup-alternative-account",
            args=[self.other.pk],
        )

        self.assertEqual(self.lookup(url=url).status_code, 404)
        self.connector.assert_not_called()

    def test_missing_write_credentials(self):
        token = encrypt_enrollment(
            self.deployment,
            {
                "installation": "first-pos",
                "mount": "/connect",
                "key_id": "read-key",
                "secret": "ab" * 32,
            },
        )

        DeploymentConnectorCredentials.objects.filter(
            deployment=self.deployment,
        ).update(encrypted_credentials=token)

        self.assertEqual(
            self.lookup().data["status"],
            "not_configured",
        )

        self.connector.assert_not_called()

    def test_ineligible_administrator(self):
        self.remote.lookup_alternative_account.return_value = {
            "status": "not_eligible",
        }

        response = self.lookup()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "not_eligible")
        self.assertNotIn("account", response.data)

    def test_shared_read_and_write_credentials_rejected(self):
        token = encrypt_enrollment(
            self.deployment,
            {
                "installation": "first-pos",
                "mount": "/connect",
                "key_id": "read-key",
                "secret": "ab" * 32,
                "reset_key_id": "read-key",
                "reset_secret": "ab" * 32,
            },
        )

        DeploymentConnectorCredentials.objects.filter(
            deployment=self.deployment,
        ).update(encrypted_credentials=token)

        self.assertEqual(
            self.lookup().data["status"],
            "unavailable",
        )

        self.connector.assert_not_called()
