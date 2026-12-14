import time
import json
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from codverts_connector.authentication import signature

from .client import ConnectorTestClient
from .test_connector import TestAdapter, CONFIG, SECRET


class LookupAdapter(TestAdapter):
    def email_lookup_accounts(self):
        return self.accounts()


LOOKUP_CONFIG = {
    **CONFIG,
    "adapter": "tests.test_email_lookup.LookupAdapter",
}


@override_settings(CODVERTS_CONNECTOR=LOOKUP_CONFIG)
class EmailLookupTests(TestCase):
    client_class = ConnectorTestClient

    def create_user(self, username, email, **fields):
        defaults = {
            "is_staff": True,
            "password": "fixture-only-password",
        }
        defaults.update(fields)

        return get_user_model().objects.create_user(
            username=username,
            email=email,
            **defaults,
        )

    def signed_get(self, target):
        timestamp = str(int(time.time()))
        nonce = uuid4().hex

        headers = {
            "X-Codverts-Key": "test-key",
            "X-Codverts-Timestamp": timestamp,
            "X-Codverts-Nonce": nonce,
            "X-Codverts-Signature": signature(
                bytes.fromhex(SECRET),
                installation="test-pos",
                key_id="test-key",
                method="GET",
                target=target,
                timestamp=timestamp,
                nonce=nonce,
            ),
        }

        return self.client.get(
            target, headers=headers, secure=True,
        )

    def post_headers(self, body):
        timestamp = str(int(time.time()))
        nonce = uuid4().hex

        return {
            "X-Codverts-Key": "test-key",
            "X-Codverts-Timestamp": timestamp,
            "X-Codverts-Nonce": nonce,
            "X-Codverts-Signature": signature(
                bytes.fromhex(SECRET),
                installation="test-pos",
                key_id="test-key",
                method="POST",
                target="/v1/accounts/lookup",
                timestamp=timestamp,
                nonce=nonce,
                body=body,
            ),
        }

    def signed_post(self, body, headers=None, secure=True):
        return self.client.post(
            "/v1/accounts/lookup",
            data=body,
            content_type="application/json",
            headers=headers or self.post_headers(body),
            secure=secure,
        )

    def lookup(self, email):
        return self.signed_post(
            json.dumps({"email": email}).encode()
        )

    def test_lookup_capability(self):
        response = self.signed_get("/v1/health")
        self.assertIn(
            "lookup_account_by_email_post",
            response.json()["capabilities"],
        )

    def test_exact_case_insensitive_match(self):
        user = self.create_user(
            "admin", "admin@allowed.test",
        )

        response = self.lookup(" ADMIN@ALLOWED.TEST ")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "status": "found",
            "account": {
                "id": str(user.pk),
                "email": "admin@allowed.test",
            },
        })
        self.assertIn(
            "no-store", response.headers["Cache-Control"],
        )

    def test_missing_account(self):
        self.assertEqual(
            self.lookup("missing@allowed.test").json(),
            {"status": "not_found"},
        )

    def test_partial_match_is_rejected(self):
        self.create_user("admin", "admin@allowed.test")

        self.assertEqual(
            self.lookup("adm@allowed.test").json(),
            {"status": "not_found"},
        )

    def test_outside_scope(self):
        self.create_user("outside", "admin@other.test")

        self.assertEqual(
            self.lookup("admin@other.test").json(),
            {"status": "not_found"},
        )

    def test_duplicate_email(self):
        self.create_user("first", "admin@allowed.test")
        self.create_user("second", "ADMIN@allowed.test")

        self.assertEqual(
            self.lookup("admin@allowed.test").json(),
            {"status": "ambiguous"},
        )

    def test_inactive_account(self):
        self.create_user(
            "inactive",
            "inactive@allowed.test",
            is_active=False,
        )

        self.assertEqual(
            self.lookup("inactive@allowed.test").json(),
            {"status": "inactive"},
        )

    def test_protected_account(self):
        self.create_user(
            "emergency", "emergency@allowed.test",
        )

        self.assertEqual(
            self.lookup("emergency@allowed.test").json(),
            {"status": "protected"},
        )

    def test_non_privileged_account(self):
        self.create_user(
            "ordinary",
            "ordinary@allowed.test",
            is_staff=False,
        )

        self.assertEqual(
            self.lookup("ordinary@allowed.test").json(),
            {"status": "not_eligible"},
        )

    def test_unusable_password(self):
        self.create_user(
            "admin",
            "admin@allowed.test",
            password=None,
        )

        self.assertEqual(
            self.lookup("admin@allowed.test").json(),
            {"status": "not_eligible"},
        )

    def test_invalid_email(self):
        self.assertEqual(
            self.lookup("invalid-email").status_code, 400,
        )

    def test_duplicate_json_fields(self):
        response = self.signed_post(
            b'{"email":"first@allowed.test","email":"second@allowed.test"}'
        )
        self.assertEqual(response.status_code, 400)

    def test_unauthorized_lookup(self):
        response = self.client.post(
            "/v1/accounts/lookup",
            data=b'{"email":"admin@allowed.test"}',
            content_type="application/json",
            secure=True,
        )
        self.assertEqual(response.status_code, 401)

    @override_settings(CODVERTS_CONNECTOR=CONFIG)
    def test_legacy_adapter_is_unsupported(self):
        self.assertEqual(
            self.lookup("admin@allowed.test").json(),
            {"status": "unsupported"},
        )

    def test_lookup_does_not_change_account(self):
        user = self.create_user(
            "admin", "admin@allowed.test",
        )

        before = get_user_model().objects.filter(
            pk=user.pk,
        ).values().get()

        self.lookup("admin@allowed.test")

        after = get_user_model().objects.filter(
            pk=user.pk,
        ).values().get()

        self.assertEqual(before, after)

    def test_get_lookup_is_disabled(self):
        response = self.signed_get("/v1/accounts/lookup")
        self.assertEqual(response.status_code, 405)

    def test_tampered_request_body(self):
        original = b'{"email":"admin@allowed.test"}'
        modified = b'{"email":"other@allowed.test"}'

        response = self.signed_post(
            modified,
            headers=self.post_headers(original),
        )

        self.assertEqual(response.status_code, 401)

    def test_replayed_request(self):
        body = b'{"email":"admin@allowed.test"}'
        headers = self.post_headers(body)

        self.assertEqual(
            self.signed_post(body, headers=headers).status_code,
            200,
        )

        self.assertEqual(
            self.signed_post(body, headers=headers).status_code,
            401,
        )

    def test_insecure_transport(self):
        response = self.signed_post(
            b'{"email":"admin@allowed.test"}',
            secure=False,
        )
        self.assertEqual(response.status_code, 401)

    def test_invalid_json_payloads(self):
        for body in (
            b'{',
            b'[]',
            b'null',
            b'{}',
            b'{"email":null}',
            b'{"email":123}',
            b'{"email":"admin@allowed.test","extra":true}',
        ):
            with self.subTest(body=body):
                self.assertEqual(
                    self.signed_post(body).status_code,
                    400,
                )

    def test_oversized_request(self):
        response = self.signed_post(b"x" * 4097)
        self.assertEqual(response.status_code, 400)

    def test_unsupported_content_type(self):
        body = b'{"email":"admin@allowed.test"}'

        response = self.client.post(
            "/v1/accounts/lookup",
            data=body,
            content_type="text/plain",
            headers=self.post_headers(body),
            secure=True,
        )

        self.assertEqual(response.status_code, 400)
