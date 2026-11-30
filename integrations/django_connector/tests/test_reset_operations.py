import json
import time
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings

from codverts_connector.authentication import signature
from codverts_connector.models import AdminResetOperation

from .test_connector import CONFIG, SECRET


RESET_SECRET = "ab" * 32
RESET_CONFIG = {**CONFIG, "reset_origin": "https://pos.example.test", "enable_reset_operations": True,
                "reset_keys": {"reset-key": RESET_SECRET}}
ENDPOINT = "/v1/operations"


@override_settings(CODVERTS_CONNECTOR=RESET_CONFIG, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ResetOperationTests(TestCase):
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
