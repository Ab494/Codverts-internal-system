import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.test import SimpleTestCase

from .account_discovery import DiscoveryError
from .account_reset_dispatch import (
    ALTERNATIVE_ACTION,
    ResetConnectorClient,
    alternative_reset_client,
)


class AlternativeResetClientTests(SimpleTestCase):
    def setUp(self):
        self.client = ResetConnectorClient(
            "https://pos.example.test/",
            "/connect",
            "fixture-installation",
            "write-key",
            "ab" * 32,
        )

        self.operation = uuid4()
        self.remote_id = "42"
        self.email = "admin@example.test"
        self.password = "synthetic-fixture-password"

        self.receipt = {
            "id": str(self.operation),
            "action": ALTERNATIVE_ACTION,
            "account_id": self.remote_id,
            "email": self.email,
            "status": "password_changed",
        }

    def submit(self):
        return self.client.set_alternative_password(
            self.operation,
            self.remote_id,
            self.email,
            self.password,
        )

    def test_password_submission(self):
        with patch.object(
            self.client, "request",
            return_value=(200, self.receipt),
        ) as request:
            self.assertEqual(self.submit(), "password_changed")

        request.assert_called_once()

        args, kwargs = request.call_args

        self.assertEqual(args, ("POST", "/v1/operations"))

        self.assertEqual(
            json.loads(kwargs["body"]),
            {
                "id": str(self.operation),
                "action": ALTERNATIVE_ACTION,
                "account_id": self.remote_id,
                "email": self.email,
                "password": self.password,
            },
        )

    def test_rejects_mismatched_receipts(self):
        for field, value in (
            ("id", str(uuid4())),
            ("action", "set_admin_password"),
            ("account_id", "99"),
            ("email", "other@example.test"),
            ("status", "queued"),
            ("status", []),
        ):
            with self.subTest(field=field):
                receipt = {**self.receipt, field: value}

                with patch.object(
                    self.client, "request",
                    return_value=(200, receipt),
                ):
                    with self.assertRaises(DiscoveryError):
                        self.submit()

    def test_rejects_missing_receipt_fields(self):
        for field in self.receipt:
            with self.subTest(field=field):
                receipt = dict(self.receipt)
                del receipt[field]

                with patch.object(
                    self.client, "request",
                    return_value=(200, receipt),
                ):
                    with self.assertRaises(DiscoveryError):
                        self.submit()

    def test_rejects_unexpected_receipt_fields(self):
        with patch.object(
            self.client, "request",
            return_value=(200, {**self.receipt, "unexpected": True}),
        ):
            with self.assertRaises(DiscoveryError):
                self.submit()

    def test_reconciliation_only_reads_receipt(self):
        with patch.object(
            self.client, "request",
            return_value=(200, self.receipt),
        ) as request:
            result = self.client.get_alternative_receipt(
                self.operation, self.remote_id, self.email,
            )

        self.assertEqual(result, "password_changed")

        request.assert_called_once_with(
            "GET",
            f"/v1/operations/{self.operation}",
            accepted_statuses=(200, 404),
        )

    def test_missing_receipt(self):
        with patch.object(
            self.client, "request",
            return_value=(404, {"code": "operation_not_found"}),
        ):
            self.assertIsNone(
                self.client.get_alternative_receipt(
                    self.operation, self.remote_id, self.email,
                )
            )

    def test_misleading_missing_receipt(self):
        with patch.object(
            self.client, "request",
            return_value=(404, {"code": "unknown_route"}),
        ):
            with self.assertRaises(DiscoveryError):
                self.client.get_alternative_receipt(
                    self.operation, self.remote_id, self.email,
                )

    def test_legacy_client_rejects_alternative_receipt(self):
        with patch.object(
            self.client, "request",
            return_value=(200, self.receipt),
        ):
            with self.assertRaises(DiscoveryError):
                self.client.get_receipt(self.operation)

    def test_invalid_identity_is_not_transmitted(self):
        for remote_id, email in (
            ("", self.email),
            ("x" * 256, self.email),
            ("bad\x01id", self.email),
            ("42", "invalid"),
            ("42", "codverts@gmail.com"),
        ):
            with self.subTest(remote_id=remote_id, email=email):
                with patch.object(self.client, "request") as request:
                    with self.assertRaises(DiscoveryError):
                        self.client.set_alternative_password(
                            self.operation, remote_id, email, self.password,
                        )

                    request.assert_not_called()

    def test_invalid_password_is_not_transmitted(self):
        for password in ("", "x" * 257, "bad\x00password", "\ud800"):
            with patch.object(self.client, "request") as request:
                with self.assertRaises(DiscoveryError):
                    self.client.set_alternative_password(
                        self.operation, self.remote_id, self.email, password,
                    )

                request.assert_not_called()

    def test_alternative_client_requires_saved_write_credentials(self):
        deployment = SimpleNamespace(
            environment_url="https://pos.example.test/",
        )

        for saved in (
            None,
            {"reset_key_id": "", "reset_secret": ""},
        ):
            with patch(
                "apps.systems.account_reset_dispatch.saved_connector_credentials",
                return_value=saved,
            ):
                with self.assertRaises(DiscoveryError):
                    alternative_reset_client(deployment)

    def test_alternative_client_uses_saved_installation(self):
        deployment = SimpleNamespace(
            environment_url="https://pos.example.test/",
        )

        saved = {
            "mount": "/connect",
            "installation": "fixture-installation",
            "reset_key_id": "write-key",
            "reset_secret": "ab" * 32,
        }

        with patch(
            "apps.systems.account_reset_dispatch.saved_connector_credentials",
            return_value=saved,
        ):
            client = alternative_reset_client(deployment)

        self.assertEqual(client.installation, "fixture-installation")
