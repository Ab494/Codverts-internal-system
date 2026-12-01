import json
import time
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from codverts_connector.authentication import signature
from codverts_connector.models import AdminResetOperation

from .client import ConnectorTestClient
from .test_connector import CONFIG, SECRET, TestAdapter


RESET_SECRET = "ab" * 32
RESET_CONFIG = {**CONFIG, "reset_origin": "https://pos.example.test", "enable_reset_operations": True,
                "reset_keys": {"reset-key": RESET_SECRET}}
ENDPOINT = "/v1/operations"


class StaffAccessAdapter(TestAdapter):
    def staff_access_accounts(self):
        return self.accounts().filter(username__in=["admin", "emergency"])


@override_settings(CODVERTS_CONNECTOR=RESET_CONFIG, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ResetOperationTests(TestCase):
    client_class = ConnectorTestClient

    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.admin = users.create_user(username="admin", email="admin@allowed.test", is_staff=True, password="fixture-password")
        cls.protected = users.create_user(username="emergency", email="emergency@allowed.test", is_staff=True, password="fixture-password")

    def headers(self, path, method, *, body=None, key="reset-key", secret=RESET_SECRET):
        timestamp, nonce = str(int(time.time())), uuid4().hex
        return {
            "X-Codverts-Key": key, "X-Codverts-Timestamp": timestamp, "X-Codverts-Nonce": nonce,
            "X-Codverts-Signature": signature(
                bytes.fromhex(secret), installation="test-pos", key_id=key, method=method,
                target=path, timestamp=timestamp, nonce=nonce, body=body,
            ),
        }

    def body(self, operation_id, account):
        return json.dumps({"id": str(operation_id), "action": "send_admin_reset", "account_id": str(account.pk)}).encode()

    def submit(self, operation_id, account):
        data = self.body(operation_id, account)
        return self.client.post(
            ENDPOINT, data, content_type="application/json", secure=True,
            headers=self.headers(ENDPOINT, "POST", body=data),
        )

    def lookup(self, operation_id):
        path = f"{ENDPOINT}/{operation_id}"
        return self.client.get(path, headers=self.headers(path, "GET"), secure=True)

    def set_password(self, operation_id, account, password):
        body = json.dumps({
            "id": str(operation_id), "account_id": str(account.pk),
            "action": "set_admin_password", "password": password,
        }).encode()
        return self.client.post(
            ENDPOINT, body, content_type="application/json", secure=True,
            headers=self.headers(ENDPOINT, "POST", body=body),
        )

    def test_direct_password_change_requires_opt_in(self):
        self.assertEqual(self.set_password(uuid4(), self.admin, "fixture-new-password").status_code, 401)
        self.assertFalse(AdminResetOperation.objects.exists())

    @override_settings(
        CODVERTS_CONNECTOR={**RESET_CONFIG, "adapter": "tests.test_reset_operations.StaffAccessAdapter",
                           "enable_staff_access": True},
        MIDDLEWARE=[
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
        ],
    )
    def test_suspend_revokes_sessions_restore_does_not_revive_them_and_recovery_is_blocked(self):
        operator = Client()
        self.assertTrue(operator.login(username="admin", password="fixture-password"))
        self.assertTrue(operator.get("/session-status/", secure=True).json()["authenticated"])

        def change(account, enabled, operation_id):
            body = json.dumps({"id": str(operation_id), "account_id": str(account.pk),
                               "action": "set_staff_access", "enabled": enabled}).encode()
            return self.client.post(
                ENDPOINT, body, content_type="application/json", secure=True,
                headers=self.headers(ENDPOINT, "POST", body=body),
            )

        self.assertEqual(change(self.protected, False, uuid4()).json()["status"], "suspend_ineligible")
        operation = uuid4()
        self.assertEqual(change(self.admin, False, operation).json()["status"], "access_suspended")
        self.assertEqual(change(self.admin, True, operation).status_code, 409)
        self.assertFalse(operator.login(username="admin", password="fixture-password"))
        self.assertEqual(change(self.admin, True, uuid4()).json()["status"], "access_restored")
        self.assertFalse(operator.get("/session-status/", secure=True).json()["authenticated"])
        self.assertTrue(operator.login(username="admin", password="fixture-password"))
        self.assertEqual(change(self.admin, False, operation).json()["status"], "access_suspended")
        self.assertTrue(operator.get("/session-status/", secure=True).json()["authenticated"])

    @override_settings(
        CODVERTS_CONNECTOR={**RESET_CONFIG, "enable_direct_password_reset": True, "enable_reset_operations": False},
        AUTH_PASSWORD_VALIDATORS=[{"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"}],
        MIDDLEWARE=[
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
        ],
    )
    def test_direct_reset_validates_changes_once_and_sends_no_email(self):
        existing_session = Client()
        self.assertTrue(existing_session.login(username=self.admin.username, password="fixture-password"))
        self.assertTrue(existing_session.get("/session-status/", secure=True).json()["authenticated"])
        health_path = "/v1/health"
        health = self.client.get(health_path, secure=True, headers=self.headers(
            health_path, "GET", key="test-key", secret=SECRET,
        )).json()
        self.assertIn("set_admin_password", health["capabilities"])
        self.assertNotIn("send_admin_reset", health["capabilities"])
        operation_id = uuid4()
        self.assertEqual(self.set_password(uuid4(), self.admin, "short").json()["status"], "password_rejected")
        self.assertEqual(
            self.set_password(uuid4(), self.protected, "fixture-new-password").json()["status"],
            "target_ineligible",
        )
        self.assertEqual(self.set_password(operation_id, self.admin, "fixture-new-password").json()["status"], "password_changed")
        self.assertEqual(self.set_password(operation_id, self.admin, "different-new-password").json()["status"], "password_changed")
        self.assertEqual(self.lookup(operation_id).json()["status"], "password_changed")
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password("fixture-new-password"))
        self.assertFalse(self.admin.check_password("fixture-password"))
        self.assertFalse(existing_session.get("/session-status/", secure=True).json()["authenticated"])
        self.assertFalse(existing_session.login(username=self.admin.username, password="fixture-password"))
        self.assertTrue(existing_session.login(username=self.admin.username, password="fixture-new-password"))
        self.assertEqual(mail.outbox, [])

    def test_idempotency_and_worker_send_at_most_once(self):
        operation_id = uuid4()
        self.assertEqual(self.submit(operation_id, self.admin).status_code, 202)
        self.assertEqual(self.submit(operation_id, self.admin).status_code, 200)
        self.assertEqual(self.submit(operation_id, self.protected).status_code, 409)
        self.assertEqual(mail.outbox, [])
        call_command("process_admin_resets")
        call_command("process_admin_resets")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(self.lookup(operation_id).json(), {"id": str(operation_id), "status": "link_sent"})
        self.assertEqual(self.submit(operation_id, self.admin).json()["status"], "link_sent")

    def test_body_signature_and_write_credential_are_checked(self):
        operation_id = uuid4()
        body = self.body(operation_id, self.admin)
        original = self.headers(ENDPOINT, "POST", body=body)
        tampered = self.client.post(ENDPOINT, self.body(operation_id, self.protected),
                                    content_type="application/json", secure=True, headers=original)
        self.assertEqual(tampered.status_code, 401)
        read_key = self.headers(ENDPOINT, "POST", body=body, key="test-key", secret=SECRET)
        self.assertEqual(self.client.post(ENDPOINT, body, content_type="application/json", secure=True, headers=read_key).status_code, 401)
        self.assertFalse(AdminResetOperation.objects.exists())
        self.assertEqual(self.client.post(ENDPOINT, body, content_type="application/json", secure=True, headers=original).status_code, 202)
        self.assertEqual(self.client.post(ENDPOINT, body, content_type="application/json", secure=True, headers=original).status_code, 401)

    def test_protected_and_demoted_targets_are_blocked(self):
        protected = self.submit(uuid4(), self.protected)
        self.assertEqual(protected.json()["status"], "target_ineligible")
        operation_id = uuid4()
        self.assertEqual(self.submit(operation_id, self.admin).status_code, 202)
        get_user_model().objects.filter(pk=self.admin.pk).update(is_staff=False)
        call_command("process_admin_resets")
        self.assertEqual(self.lookup(operation_id).json()["status"], "target_ineligible")
        self.assertEqual(mail.outbox, [])

    def test_uncertain_delivery_is_never_retried(self):
        operation_id = uuid4()
        self.assertEqual(self.submit(operation_id, self.admin).status_code, 202)
        with patch("codverts_connector.management.commands.process_admin_resets.send_admin_reset_link",
                   side_effect=TimeoutError) as send:
            call_command("process_admin_resets")
            call_command("process_admin_resets")
        self.assertEqual(send.call_count, 1)
        self.assertEqual(self.lookup(operation_id).json()["status"], "needs_review")

    def test_expired_and_abandoned_operations_are_never_sent(self):
        expired, abandoned = uuid4(), uuid4()
        for operation_id in (expired, abandoned):
            self.assertEqual(self.submit(operation_id, self.admin).status_code, 202)
        old = int(time.time()) - 400
        AdminResetOperation.objects.filter(operation_id=expired).update(created_epoch=old)
        AdminResetOperation.objects.filter(operation_id=abandoned).update(status="processing", claimed_epoch=old)
        call_command("process_admin_resets")
        self.assertEqual(self.lookup(expired).json()["status"], "expired")
        self.assertEqual(self.lookup(abandoned).json()["status"], "needs_review")
        self.assertEqual(mail.outbox, [])
