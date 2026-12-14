import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, TestCase

from apps.clients.models import Client

from .account_discovery import DiscoveryClient, DiscoveryError, parse_origin, public_addresses, sync_accounts
from .account_management_models import DeploymentAccountDiscoveryState, ManagedDeploymentAccount
from .models import Deployment


def connector():
    return DiscoveryClient("https://pos.example.test/", "/connect", "test-pos", "test-key", "ab" * 32)


def account(identifier):
    return {"id": identifier, "display_name": "Staging admin", "status": "active",
            "eligible_admin": True, "protected": False}


class ConnectionSecurityTests(SimpleTestCase):
    def test_shared_admin_requires_a_unique_designation_and_expected_login(self):
        remote = connector()
        health = {"installation_id": "test-pos", "version": 1,
                  "capabilities": ["discover_accounts", "admin_reset_eligibility"]}
        shared = {**account("1"), "is_rotation_account": True, "login": "Codverts@gmail.com"}
        old = {**account("2"), "login": "codverts@gmail.com"}
        remote.get = Mock(side_effect=[health, {"results": [shared, old], "next_cursor": None}])
        snapshot = remote.snapshots()
        self.assertTrue(snapshot["1"]["is_rotation_account"])
        self.assertFalse(snapshot["2"]["is_rotation_account"])
        self.assertNotIn("login", snapshot["1"])
        for records in ([{**shared, "login": "other@example.test"}], [shared, {**shared, "id": "2"}]):
            remote.get = Mock(side_effect=[health, {"results": records, "next_cursor": None}])
            with self.assertRaisesMessage(DiscoveryError, "invalid shared super-admin designation"):
                remote.snapshots()

    def test_rejects_unsafe_origins_and_mixed_dns_answers(self):
        for url in ("http://pos.example.test", "https://test@pos.example.test", "https://pos.example.test:8080",
                    "https://pos.example.test/?redirect=test"):
            with self.subTest(url=url), self.assertRaises(DiscoveryError):
                parse_origin(url)
        replies = [(None, None, None, None, ("8.8.8.8", 443)), (None, None, None, None, ("127.0.0.1", 443))]
        with patch("socket.getaddrinfo", return_value=replies), self.assertRaises(DiscoveryError):
            public_addresses("pos.example.test")

    def test_rejects_other_installations_and_duplicate_accounts(self):
        remote = connector()
        remote.get = Mock(return_value={"installation_id": "wrong-pos", "version": 1, "capabilities": []})
        with self.assertRaises(DiscoveryError):
            remote.snapshots()
        self.assertEqual(remote.get.call_count, 1)
        health = {"installation_id": "test-pos", "version": 1,
                  "capabilities": ["discover_accounts", "admin_reset_eligibility"]}
        remote.get = Mock(side_effect=[
            health, {"results": [account("1")], "next_cursor": "next"},
            {"results": [account("1")], "next_cursor": None},
        ])
        with self.assertRaises(DiscoveryError):
            remote.snapshots()

    def test_pagination_keeps_only_required_metadata(self):
        remote = connector()
        health = {"installation_id": "test-pos", "version": 1,
                  "capabilities": ["discover_accounts", "admin_reset_eligibility"]}
        remote.get = Mock(side_effect=[
            health, {"results": [{**account("1"), "login": "unused@example.test"}], "next_cursor": "next"},
            {"results": [{**account("2"), "protected": True}], "next_cursor": None},
        ])
        records = remote.snapshots()
        self.assertEqual(list(records), ["1", "2"])
        self.assertNotIn("login", records["1"])
        self.assertTrue(records["2"]["protected"])
        remote.get.assert_called_with("/v1/accounts", limit=100, cursor="next")


class SnapshotTests(TestCase):
    def test_pipeline_enrolls_only_the_selected_deployment_using_its_own_credentials(self):
        client = Client.objects.create(name="Fixture")
        first = Deployment.objects.create(client=client, environment_url="https://first.example.test/")
        second = Deployment.objects.create(client=client, environment_url="https://second.example.test/")
        entries = []
        for label, deployment in (("FIRST", first), ("SECOND", second)):
            entries.append({
                "deployment_id": deployment.pk, "origin": deployment.environment_url,
                "installation_id": label.lower(), "mount": "/connect", "key_id": "write",
                "secret_env": f"CODVERTS_RESET_SECRET_{label}",
                "discovery_key_id": "read", "discovery_secret_env": f"CODVERTS_DISCOVERY_SECRET_{label}",
            })
        health = {"installation_id": "second", "version": 1,
                  "capabilities": ["discover_accounts", "admin_reset_eligibility", "set_admin_password"]}

        def get(remote, path, **query):
            self.assertEqual((remote.host, remote.key_id, remote.secret), ("second.example.test", "read", bytes.fromhex("ab" * 32)))
            return health if path == "/v1/health" else {"results": [account("1")], "next_cursor": None}

        with TemporaryDirectory() as directory:
            path = Path(directory) / "reset-deployments.json"
            path.write_text(json.dumps(entries))
            with (
                patch.dict("os.environ", {
                    "CODVERTS_RESET_DEPLOYMENTS_FILE": str(path),
                    "CODVERTS_DISCOVERY_SECRET_SECOND": "ab" * 32, "CODVERTS_RESET_SECRET_SECOND": "cd" * 32,
                }),
                patch.object(DiscoveryClient, "get", autospec=True, side_effect=get) as discovery,
                patch("apps.systems.account_reset_dispatch.ResetConnectorClient.get_receipt", autospec=True, return_value=None) as receipt,
            ):
                call_command("sync_managed_accounts", second.pk, configured=True, validate_config=True, stdout=StringIO())
                discovery.assert_not_called()
                receipt.assert_not_called()
                self.assertFalse(DeploymentAccountDiscoveryState.objects.exists())
                call_command("sync_managed_accounts", second.pk, configured=True, check_only=True, stdout=StringIO())
                self.assertFalse(DeploymentAccountDiscoveryState.objects.exists())
                call_command("sync_managed_accounts", second.pk, configured=True, stdout=StringIO())
                self.assertEqual(DeploymentAccountDiscoveryState.objects.get().deployment, second)
                self.assertEqual(ManagedDeploymentAccount.objects.get().deployment, second)
                writer = receipt.call_args.args[0]
                self.assertEqual((writer.host, writer.key_id, writer.secret), ("second.example.test", "write", bytes.fromhex("cd" * 32)))
                second.environment_url = "https://changed.example.test/"
                second.save(update_fields=["environment_url"])
                with self.assertRaisesMessage(CommandError, "The configured origin differs from the deployment record."):
                    call_command("sync_managed_accounts", second.pk, configured=True, stdout=StringIO())
                self.assertEqual(receipt.call_count, 2)

    def test_enrollment_checks_reset_access_and_is_safe_to_repeat(self):
        deployment = Deployment.objects.create(
            client=Client.objects.create(name="Fixture"), environment_url="https://pos.example.test",
        )
        options = {
            "origin": deployment.environment_url, "installation": "test-pos",
            "key_id": "read", "reset_key_id": "write",
        }
        health = {"installation_id": "test-pos", "version": 1,
                  "capabilities": ["discover_accounts", "admin_reset_eligibility", "set_admin_password"]}

        def get(path, **query):
            return health if path == "/v1/health" else {"results": [account("1")], "next_cursor": None}

        with (
            patch.dict("os.environ", {"CODVERTS_DISCOVERY_SECRET": "ab" * 32, "CODVERTS_ENROLLMENT_RESET_SECRET": "bc" * 32}),
            patch.object(DiscoveryClient, "get", side_effect=get),
            patch("apps.systems.account_reset_dispatch.ResetConnectorClient.get_receipt", return_value=None) as probe,
        ):
            output = StringIO()
            call_command("sync_managed_accounts", deployment.pk, check_only=True, stdout=output, **options)
            self.assertIn("No enrollment changes saved", output.getvalue())
            self.assertFalse(DeploymentAccountDiscoveryState.objects.exists())
            self.assertFalse(ManagedDeploymentAccount.objects.exists())
            for _ in range(2):
                call_command("sync_managed_accounts", deployment.pk, stdout=StringIO(), **options)
            self.assertEqual(probe.call_count, 3)
            self.assertEqual(DeploymentAccountDiscoveryState.objects.filter(deployment=deployment).count(), 1)
            self.assertEqual(ManagedDeploymentAccount.objects.filter(deployment=deployment).count(), 1)
            verified_at = ManagedDeploymentAccount.objects.get(deployment=deployment).verified_at
            probe.side_effect = DiscoveryError("Write credential rejected.")
            with self.assertRaisesMessage(CommandError, "Write credential rejected."):
                call_command("sync_managed_accounts", deployment.pk, stdout=StringIO(), **options)
            self.assertEqual(ManagedDeploymentAccount.objects.get(deployment=deployment).verified_at, verified_at)

    def test_failed_sync_keeps_existing_records_and_complete_sync_disables_missing_targets(self):
        client = Client.objects.create(name="Fixture")
        deployment = Deployment.objects.create(client=client, environment_url="https://pos.example.test")
        other = Deployment.objects.create(client=client, environment_url="https://other.example.test")
        payload = {"display_name": "Staging admin", "enabled": True, "eligible_admin": True, "protected": False}
        first = Mock(installation="test-pos")
        first.snapshots.return_value = {"one": payload}
        self.assertEqual(sync_accounts(deployment, first), 1)
        self.assertEqual(sync_accounts(other, first), 1)
        broken = Mock(installation="test-pos")
        broken.snapshots.side_effect = DiscoveryError("Incomplete")
        with self.assertRaises(DiscoveryError):
            sync_accounts(deployment, broken)
        self.assertTrue(ManagedDeploymentAccount.objects.get(deployment=deployment).enabled)
        first.snapshots.return_value = {}
        self.assertEqual(sync_accounts(deployment, first), 0)
        missing = ManagedDeploymentAccount.objects.get(deployment=deployment)
        self.assertFalse(missing.enabled)
        self.assertFalse(missing.eligible_admin)
        self.assertTrue(missing.protected)
        self.assertTrue(ManagedDeploymentAccount.objects.get(deployment=other).enabled)
        changed = Mock(installation="different-pos")
        with self.assertRaises(DiscoveryError):
            sync_accounts(deployment, changed)
        changed.snapshots.assert_not_called()


class EmailLookupClientTests(SimpleTestCase):

    def setUp(self):
        self.remote = connector()
        self.remote.capabilities = Mock(
            return_value=["lookup_account_by_email_post"]
        )
        self.remote.request = Mock()

    def test_lookup_uses_signed_post_transport(self):
        self.remote.request.return_value = (
            200,
            {
                "status": "found",
                "account": {
                    "id": "42",
                    "email": "admin@example.test",
                },
            },
        )

        result = self.remote.lookup_account(
            " ADMIN@EXAMPLE.TEST "
        )

        self.assertEqual(result["status"], "found")
        self.assertEqual(result["account"]["id"], "42")

        self.remote.capabilities.assert_called_once_with()

        self.remote.request.assert_called_once_with(
            "POST",
            "/v1/accounts/lookup",
            body=b'{"email":"admin@example.test"}',
        )

    def test_legacy_connector_is_unsupported(self):
        self.remote.capabilities.return_value = [
            "discover_accounts",
            "admin_reset_eligibility",
            "lookup_account_by_email",
        ]

        self.assertEqual(
            self.remote.lookup_account("admin@example.test"),
            {"status": "unsupported"},
        )

        self.remote.request.assert_not_called()

    def test_invalid_email_does_not_contact_connector(self):
        for email in (None, True, "", "invalid-email", "a" * 255):
            with self.subTest(email=email):
                with self.assertRaises(DiscoveryError):
                    self.remote.lookup_account(email)

        self.remote.capabilities.assert_not_called()
        self.remote.request.assert_not_called()

    def test_supported_lookup_statuses(self):
        for status in (
            "not_found",
            "ambiguous",
            "protected",
            "inactive",
            "not_eligible",
            "unsupported",
        ):
            with self.subTest(status=status):
                self.remote.request.return_value = (
                    200, {"status": status},
                )

                self.assertEqual(
                    self.remote.lookup_account("admin@example.test"),
                    {"status": status},
                )

    def test_rejects_mismatched_account_email(self):
        self.remote.request.return_value = (
            200,
            {
                "status": "found",
                "account": {
                    "id": "42",
                    "email": "other@example.test",
                },
            },
        )

        with self.assertRaises(DiscoveryError):
            self.remote.lookup_account("admin@example.test")

    def test_rejects_invalid_remote_account_ids(self):
        for remote_id in (None, True, 42, "", "a" * 256, "a\nb"):
            with self.subTest(remote_id=remote_id):
                self.remote.request.return_value = (
                    200,
                    {
                        "status": "found",
                        "account": {
                            "id": remote_id,
                            "email": "admin@example.test",
                        },
                    },
                )

                with self.assertRaises(DiscoveryError):
                    self.remote.lookup_account("admin@example.test")

    def test_rejects_malformed_lookup_responses(self):
        for result in (
            {},
            {"status": "ready"},
            {"status": "found"},
            {"status": "found", "account": []},
            {"status": "not_found", "account": {"id": "42"}},
            {
                "status": "found",
                "account": {
                    "id": "42",
                    "email": "admin@example.test",
                    "protected": False,
                },
            },
        ):
            with self.subTest(result=result):
                self.remote.request.return_value = (200, result)

                with self.assertRaises(DiscoveryError):
                    self.remote.lookup_account("admin@example.test")

    def test_failed_identity_verification_stops_lookup(self):
        self.remote.capabilities.side_effect = DiscoveryError(
            "Connector identity mismatch."
        )

        with self.assertRaises(DiscoveryError):
            self.remote.lookup_account("admin@example.test")

        self.remote.request.assert_not_called()
