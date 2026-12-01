import time
from urllib.parse import urlencode
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from codverts_connector.authentication import nonce_timestamp, signature
from codverts_connector.models import RequestNonce

from .client import ConnectorTestClient


SECRET = "fe" * 32
CONFIG = {"installation_id": "test-pos", "keys": {"test-key": SECRET}, "adapter": "tests.test_connector.TestAdapter"}


class TestAdapter:
    def accounts(self):
        return get_user_model().objects.filter(email__endswith="@allowed.test")

    def reset_admins(self):
        return self.accounts().filter(is_staff=True)

    def search(self, queryset, search):
        return get_user_model().objects.filter(username__icontains=search)

    def display_name(self, user):
        return user.username

    def login(self, user):
        return user.email

    def status(self, user):
        return "active" if user.is_active else "suspended"

    def is_privileged(self, user):
        return user.is_staff

    def is_protected(self, user):
        return user.username == "emergency"


@override_settings(CODVERTS_CONNECTOR=CONFIG)
class ConnectorTests(TestCase):
    client_class = ConnectorTestClient

    def headers(self, target, *, timestamp=None, nonce=None):
        timestamp = str(int(time.time()) if timestamp is None else timestamp)
        nonce = nonce or uuid4().hex
        return {
            "X-Codverts-Key": "test-key",
            "X-Codverts-Timestamp": timestamp,
            "X-Codverts-Nonce": nonce,
            "X-Codverts-Signature": signature(
                bytes.fromhex(SECRET), installation="test-pos", key_id="test-key",
                method="GET", target=target, timestamp=timestamp, nonce=nonce,
            ),
        }

    def signed_get(self, target):
        return self.client.get(target, headers=self.headers(target), secure=True)

    def test_connection_identity_requires_tls_fresh_signature_and_unused_nonce(self):
        target = "/v1/health"
        header = self.headers(target)
        self.assertEqual(self.client.get(target, secure=True).status_code, 401)
        self.assertEqual(self.client.get(target, headers=header).status_code, 401)
        self.assertEqual(self.client.get(target + "?altered=1", secure=True, headers=header).status_code, 401)
        self.assertEqual(self.client.get(target, secure=True, headers=self.headers(target, timestamp=int(time.time()) - 120)).status_code, 401)
        self.assertEqual(RequestNonce.objects.count(), 0)
        response = self.client.get(target, secure=True, headers=header)
        self.assertEqual(response.json(), {
            "installation_id": "test-pos", "version": 1, "capabilities": ["discover_accounts", "admin_reset_eligibility"],
        })
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(self.client.get(target, secure=True, headers=header).status_code, 401)

    def test_discovery_is_scoped_cursor_paginated_and_sanitized(self):
        users = get_user_model().objects
        users.create_user(username="outside", email="outside@other.test")
        users.create_user(username="ordinary", email="ordinary@allowed.test")
        users.create_user(username="emergency", email="emergency@allowed.test", is_staff=True, password="fixture-testing-only")
        first = self.signed_get("/v1/accounts?limit=1").json()
        self.assertEqual([row["login"] for row in first["results"]], ["ordinary@allowed.test"])
        cursor = first["next_cursor"]
        next_page = self.signed_get("/v1/accounts?" + urlencode({"limit": 1, "cursor": cursor})).json()
        self.assertEqual(next_page["results"][0]["login"], "emergency@allowed.test")
        self.assertTrue(next_page["results"][0]["protected"])
        self.assertTrue(next_page["results"][0]["privileged"])
        self.assertFalse(next_page["results"][0]["eligible_admin"])
        self.assertFalse(first["results"][0]["eligible_admin"])
        self.assertNotIn("password", next_page["results"][0])
        self.assertIsNone(next_page["next_cursor"])
        self.assertEqual(self.signed_get("/v1/accounts?search=outside").json()["results"], [])
        invalid = "/v1/accounts?" + urlencode({"search": "outside", "cursor": cursor})
        self.assertEqual(self.signed_get(invalid).status_code, 400)
        self.assertEqual(self.signed_get("/v1/accounts?limit=101").status_code, 400)


    def test_active_staff_with_a_usable_password_is_reset_eligible(self):
        get_user_model().objects.create_user(
            username="operator", email="operator@allowed.test", is_staff=True, password="fixture-only-password",
        )
        row = self.signed_get("/v1/accounts").json()["results"][0]
        self.assertTrue(row["eligible_admin"])

    @override_settings(USE_TZ=False)
    def test_nonce_expiry_supports_naive_database_timestamps(self):
        target = "/v1/health"
        header = self.headers(target)
        self.assertEqual(self.client.get(target, headers=header, secure=True).status_code, 200)
        self.assertIsNone(RequestNonce.objects.get().expires_at.tzinfo)
        RequestNonce.objects.create(fingerprint="0" * 64, expires_at=nonce_timestamp(time.time() - 1))
        call_command("prune_connector_nonces")
        self.assertEqual(RequestNonce.objects.count(), 1)
        self.assertEqual(self.client.get(target, headers=header, secure=True).status_code, 401)
