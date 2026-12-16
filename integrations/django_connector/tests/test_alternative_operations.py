import json
import time
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from codverts_connector.authentication import signature
from codverts_connector.models import AdminResetOperation

from .client import ConnectorTestClient
from .test_connector import TestAdapter, SECRET
from .test_reset_operations import RESET_CONFIG, RESET_SECRET


ACTION = "set_alternative_admin_password"
ENDPOINT = "/v1/operations"
EMAIL = "alternative@allowed.test"
OLD_PASSWORD = "fixture-original-password"
NEW_PASSWORD = "fixture-replacement-password"


class AlternativeAdapter(TestAdapter):
    discovery_only = False

    @property
    def alternative_rotation_policy(self):
        return {
            account_id: EMAIL
            for account_id in get_user_model().objects
            .filter(username="alternative")
            .values_list("pk", flat=True)
        }

    def alternative_identity_accounts(self):
        return get_user_model().objects.all()

    def is_alternative_rotation_account(self, user):
        return (
            user.username == "alternative"
            and user.email.lower() == EMAIL
            and user.is_active
            and user.is_staff
            and not self.is_protected(user)
        )

    def is_rotation_account(self, user):
        return False


CONFIG = {
    **RESET_CONFIG,
    "adapter": (
        "tests.test_alternative_operations.AlternativeAdapter"
    ),
    "enable_direct_password_reset": True,
    "enable_alternative_password_reset": True,
}


@override_settings(
    CODVERTS_CONNECTOR=CONFIG,
    PASSWORD_HASHERS=[
        "django.contrib.auth.hashers.MD5PasswordHasher"
    ],
    AUTH_PASSWORD_VALIDATORS=[
        {
            "NAME": (
                "django.contrib.auth.password_validation."
                "MinimumLengthValidator"
            )
        }
    ],
)
class AlternativeOperationTests(TestCase):
    client_class = ConnectorTestClient

    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects

        cls.admin = users.create_user(
            username="alternative",
            email=EMAIL,
            is_staff=True,
            password=OLD_PASSWORD,
        )

        cls.protected = users.create_user(
            username="emergency",
            email="emergency@allowed.test",
            is_staff=True,
            password=OLD_PASSWORD,
        )

    def headers(
        self, path, method, body=None,
        key="reset-key", secret=RESET_SECRET,
    ):
        timestamp = str(int(time.time()))
        nonce = uuid4().hex

        return {
            "X-Codverts-Key": key,
            "X-Codverts-Timestamp": timestamp,
            "X-Codverts-Nonce": nonce,
            "X-Codverts-Signature": signature(
                bytes.fromhex(secret),
                installation="test-pos",
                key_id=key,
                method=method,
                target=path,
                timestamp=timestamp,
                nonce=nonce,
                body=body,
            ),
        }

    def submit(
        self, operation_id=None, account=None,
        email=EMAIL, password=NEW_PASSWORD,
        action=ACTION, read_only=False,
    ):
        account = account or self.admin

        payload = {
            "id": str(operation_id or uuid4()),
            "account_id": str(account.pk),
            "action": action,
            "password": password,
        }

        if action == ACTION:
            payload["email"] = email

        body = json.dumps(payload).encode()

        credentials = (
            {"key": "test-key", "secret": SECRET}
            if read_only else {}
        )

        return self.client.post(
            ENDPOINT,
            body,
            content_type="application/json",
            secure=True,
            headers=self.headers(
                ENDPOINT, "POST", body, **credentials,
            ),
        )

    def assert_password_unchanged(self):
        self.admin.refresh_from_db()
        self.assertTrue(
            self.admin.check_password(OLD_PASSWORD)
        )

    def test_successful_password_change(self):
        operation_id = uuid4()

        response = self.submit(operation_id)

        self.assertEqual(response.status_code, 200)

        expected = {
            "id": str(operation_id),
            "status": "password_changed",
            "action": ACTION,
            "account_id": str(self.admin.pk),
            "email": EMAIL,
        }

        self.assertEqual(response.json(), expected)

        self.admin.refresh_from_db()
        self.assertTrue(
            self.admin.check_password(NEW_PASSWORD)
        )
        self.assertFalse(
            self.admin.check_password(OLD_PASSWORD)
        )

        path = f"{ENDPOINT}/{operation_id}"

        receipt = self.client.get(
            path,
            secure=True,
            headers=self.headers(path, "GET"),
        )

        self.assertEqual(receipt.json(), expected)

    def test_idempotent_execution(self):
        operation_id = uuid4()

        first = self.submit(operation_id)
        second = self.submit(
            operation_id,
            password="different-fixture-password",
        )

        self.assertEqual(first.json(), second.json())
        self.assertEqual(
            AdminResetOperation.objects.count(), 1,
        )

        self.admin.refresh_from_db()
        self.assertTrue(
            self.admin.check_password(NEW_PASSWORD)
        )

    def test_wrong_email(self):
        response = self.submit(
            email="wrong@allowed.test",
        )

        self.assertEqual(
            response.json()["status"],
            "target_ineligible",
        )
        self.assert_password_unchanged()

    def test_protected_account(self):
        response = self.submit(
            account=self.protected,
            email=self.protected.email,
        )

        self.assertEqual(
            response.json()["status"],
            "target_ineligible",
        )

        self.protected.refresh_from_db()
        self.assertTrue(
            self.protected.check_password(OLD_PASSWORD)
        )

    def test_duplicate_email_outside_allowlist(self):
        get_user_model().objects.create_user(
            username="duplicate",
            email=EMAIL.upper(),
            is_staff=False,
            is_active=False,
            password=OLD_PASSWORD,
        )

        response = self.submit()

        self.assertEqual(
            response.json()["status"],
            "target_ineligible",
        )
        self.assert_password_unchanged()

    def test_demoted_account(self):
        get_user_model().objects.filter(
            pk=self.admin.pk,
        ).update(is_staff=False)

        self.assertEqual(
            self.submit().json()["status"],
            "target_ineligible",
        )
        self.assert_password_unchanged()

    def test_inactive_account(self):
        get_user_model().objects.filter(
            pk=self.admin.pk,
        ).update(is_active=False)

        self.assertEqual(
            self.submit().json()["status"],
            "target_ineligible",
        )
        self.assert_password_unchanged()

    def test_password_policy_rejection(self):
        self.assertEqual(
            self.submit(password="short").json()["status"],
            "password_rejected",
        )
        self.assert_password_unchanged()

    def test_read_credentials_cannot_change_password(self):
        self.assertEqual(
            self.submit(read_only=True).status_code,
            401,
        )

        self.assertFalse(
            AdminResetOperation.objects.exists()
        )
        self.assert_password_unchanged()

    def test_alternative_rotation_requires_opt_in(self):
        with override_settings(
            CODVERTS_CONNECTOR={
                **CONFIG,
                "enable_alternative_password_reset": False,
            }
        ):
            self.assertEqual(
                self.submit().status_code, 401,
            )

        self.assert_password_unchanged()

    def test_receipt_email_conflict(self):
        operation_id = uuid4()

        self.assertEqual(
            self.submit(operation_id).status_code, 200,
        )

        self.assertEqual(
            self.submit(
                operation_id,
                email="different@allowed.test",
            ).status_code,
            409,
        )

    def test_receipt_account_conflict(self):
        operation_id = uuid4()

        self.assertEqual(
            self.submit(operation_id).status_code, 200,
        )

        self.assertEqual(
            self.submit(
                operation_id,
                account=self.protected,
            ).status_code,
            409,
        )

    def test_legacy_operation_cannot_reuse_alternative_receipt(self):
        operation_id = uuid4()

        self.assertEqual(
            self.submit(operation_id).status_code, 200,
        )

        self.assertEqual(
            self.submit(
                operation_id,
                action="set_admin_password",
            ).status_code,
            409,
        )

    def test_alternative_operation_cannot_reuse_legacy_receipt(self):
        operation_id = uuid4()

        AdminResetOperation.objects.create(
            installation_id="test-pos",
            operation_id=operation_id,
            remote_id=str(self.admin.pk),
            status="password_changed",
            created_epoch=int(time.time()),
        )

        self.assertEqual(
            self.submit(operation_id).status_code,
            409,
        )
        self.assert_password_unchanged()

    def test_capability_advertised(self):
        path = "/v1/health"

        response = self.client.get(
            path,
            secure=True,
            headers=self.headers(
                path,
                "GET",
                key="test-key",
                secret=SECRET,
            ),
        )

        self.assertIn(
            ACTION,
            response.json()["capabilities"],
        )

    def lookup(self, email=EMAIL, *, body=None, secure=True,
               headers=None, path="/v1/accounts/alternative-lookup"):
        if body is None:
            body = json.dumps({"email": email}).encode()

        if headers is None:
            headers = self.headers(
                path, "POST", body,
                key="test-key", secret=SECRET,
            )

        return self.client.post(
            path,
            body,
            content_type="application/json",
            secure=secure,
            headers=headers,
        )

    def test_alternative_lookup_authorized(self):
        response = self.lookup()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "status": "found",
            "account": {
                "id": str(self.admin.pk),
                "email": EMAIL,
            },
        })

        self.assertFalse(AdminResetOperation.objects.exists())
        self.assert_password_unchanged()

    def test_alternative_lookup_normalizes_email(self):
        response = self.lookup(f"  {EMAIL.upper()}  ")

        self.assertEqual(response.json()["status"], "found")
        self.assertEqual(response.json()["account"]["email"], EMAIL)

    def test_alternative_lookup_unauthorized_accounts(self):
        for email in (
            self.protected.email,
            "unknown@allowed.test",
            "codverts@gmail.com",
        ):
            with self.subTest(email=email):
                self.assertEqual(
                    self.lookup(email).json(),
                    {"status": "not_eligible"},
                )

    def test_alternative_lookup_duplicate_email(self):
        get_user_model().objects.create_user(
            username="duplicate",
            email=EMAIL.upper(),
            is_active=False,
            password=OLD_PASSWORD,
        )

        self.assertEqual(
            self.lookup().json(),
            {"status": "not_eligible"},
        )

    def test_alternative_lookup_changed_email(self):
        get_user_model().objects.filter(
            pk=self.admin.pk,
        ).update(email="changed@allowed.test")

        for email in (EMAIL, "changed@allowed.test"):
            self.assertEqual(
                self.lookup(email).json(),
                {"status": "not_eligible"},
            )

    def test_alternative_lookup_inactive_account(self):
        get_user_model().objects.filter(
            pk=self.admin.pk,
        ).update(is_active=False)

        self.assertEqual(
            self.lookup().json(),
            {"status": "not_eligible"},
        )

    def test_alternative_lookup_demoted_account(self):
        get_user_model().objects.filter(
            pk=self.admin.pk,
        ).update(is_staff=False)

        self.assertEqual(
            self.lookup().json(),
            {"status": "not_eligible"},
        )

    def test_alternative_lookup_revoked_policy(self):
        from unittest.mock import PropertyMock, patch

        with patch.object(
            AlternativeAdapter,
            "alternative_rotation_policy",
            new_callable=PropertyMock,
            return_value={},
        ):
            self.assertEqual(
                self.lookup().json(),
                {"status": "unsupported"},
            )

    def test_alternative_lookup_disabled(self):
        with override_settings(CODVERTS_CONNECTOR={
            **CONFIG,
            "enable_alternative_password_reset": False,
        }):
            self.assertEqual(
                self.lookup().json(),
                {"status": "unsupported"},
            )

    def test_alternative_lookup_discovery_only(self):
        from unittest.mock import patch

        with patch.object(
            AlternativeAdapter, "discovery_only", True,
        ):
            self.assertEqual(
                self.lookup().json(),
                {"status": "unsupported"},
            )

    def test_alternative_lookup_invalid_signature(self):
        path = "/v1/accounts/alternative-lookup"
        body = json.dumps({"email": EMAIL}).encode()

        headers = self.headers(
            path, "POST", body,
            key="test-key", secret=SECRET,
        )

        headers["X-Codverts-Signature"] = "0" * 64

        self.assertEqual(
            self.lookup(body=body, headers=headers).status_code,
            401,
        )

    def test_alternative_lookup_replay_rejected(self):
        path = "/v1/accounts/alternative-lookup"
        body = json.dumps({"email": EMAIL}).encode()

        headers = self.headers(
            path, "POST", body,
            key="test-key", secret=SECRET,
        )

        self.assertEqual(
            self.lookup(body=body, headers=headers).status_code,
            200,
        )

        self.assertEqual(
            self.lookup(body=body, headers=headers).status_code,
            401,
        )

    def test_alternative_lookup_invalid_payload(self):
        for body in (
            b"{",
            b"[]",
            b'{"email":"invalid"}',
            b'{"email":null}',
            b'{"email":"a@example.test","email":"b@example.test"}',
            b'{"email":"a@example.test","extra":true}',
            b"\xff",
        ):
            with self.subTest(body=body):
                self.assertEqual(
                    self.lookup(body=body).status_code,
                    400,
                )

    def test_alternative_lookup_insecure_request(self):
        self.assertEqual(
            self.lookup(secure=False).status_code,
            401,
        )

    def test_alternative_lookup_rejects_query_string(self):
        self.assertEqual(
            self.lookup(
                path="/v1/accounts/alternative-lookup?extra=1",
            ).status_code,
            400,
        )

    def test_alternative_lookup_capability_advertised(self):
        path = "/v1/health"

        response = self.client.get(
            path,
            secure=True,
            headers=self.headers(
                path, "GET",
                key="test-key", secret=SECRET,
            ),
        )

        self.assertIn(
            "lookup_alternative_admin_post",
            response.json()["capabilities"],
        )
