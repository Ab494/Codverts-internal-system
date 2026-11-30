from unittest.mock import Mock, patch

from django.test import SimpleTestCase, TestCase

from apps.clients.models import Client

from .account_discovery import DiscoveryClient, DiscoveryError, parse_origin, public_addresses, sync_accounts
from .account_management_models import ManagedDeploymentAccount
from .models import Deployment


def connector():
    return DiscoveryClient("https://pos.example.test/", "/connect", "test-pos", "test-key", "ab" * 32)


def account(identifier):
    return {"id": identifier, "display_name": "Staging admin", "status": "active",
            "eligible_admin": True, "protected": False}


class ConnectionSecurityTests(SimpleTestCase):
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
