from unittest.mock import patch

from django.test import SimpleTestCase

from .account_discovery import DiscoveryClient, DiscoveryError


class AlternativeLookupClientTests(SimpleTestCase):
    def setUp(self):
        self.client = DiscoveryClient(
            "https://pos.example.test",
            "/connect",
            "fixture-installation",
            "read-key",
            "ab" * 32,
        )

        self.capabilities = [
            "discover_accounts",
            "admin_reset_eligibility",
            "lookup_alternative_admin_post",
            "set_alternative_admin_password",
        ]

        self.result = {
            "status": "found",
            "account": {
                "id": "42",
                "email": "admin@example.test",
            },
        }

    def test_authorized_lookup(self):
        with (
            patch.object(
                self.client, "capabilities",
                return_value=self.capabilities,
            ),
            patch.object(
                self.client, "request",
                return_value=(200, self.result),
            ) as request,
        ):
            result = self.client.lookup_alternative_account(
                " ADMIN@EXAMPLE.TEST ",
            )

        self.assertEqual(result, self.result)

        request.assert_called_once_with(
            "POST",
            "/v1/accounts/alternative-lookup",
            body=b'{"email":"admin@example.test"}',
        )

    def test_both_capabilities_are_required(self):
        for missing in (
            "lookup_alternative_admin_post",
            "set_alternative_admin_password",
        ):
            with self.subTest(missing=missing):
                with (
                    patch.object(
                        self.client, "capabilities",
                        return_value=[
                            item for item in self.capabilities
                            if item != missing
                        ],
                    ),
                    patch.object(self.client, "request") as request,
                ):
                    self.assertEqual(
                        self.client.lookup_alternative_account(
                            "admin@example.test",
                        ),
                        {"status": "unsupported"},
                    )

                    request.assert_not_called()

    def test_shared_administrator_is_excluded(self):
        with patch.object(self.client, "capabilities") as capabilities:
            self.assertEqual(
                self.client.lookup_alternative_account(
                    "codverts@gmail.com",
                ),
                {"status": "not_eligible"},
            )

            capabilities.assert_not_called()

    def test_invalid_email_never_contacts_connector(self):
        with patch.object(self.client, "capabilities") as capabilities:
            for email in ("", None, "invalid", "a" * 255):
                with self.subTest(email=email):
                    with self.assertRaises(DiscoveryError):
                        self.client.lookup_alternative_account(email)

            capabilities.assert_not_called()

    def test_valid_negative_results(self):
        for status in ("not_eligible", "unsupported"):
            with self.subTest(status=status):
                result = {"status": status}

                with (
                    patch.object(
                        self.client, "capabilities",
                        return_value=self.capabilities,
                    ),
                    patch.object(
                        self.client, "request",
                        return_value=(200, result),
                    ),
                ):
                    self.assertEqual(
                        self.client.lookup_alternative_account(
                            "admin@example.test",
                        ),
                        result,
                    )

    def test_mismatched_email_rejected(self):
        result = {
            "status": "found",
            "account": {
                "id": "42",
                "email": "different@example.test",
            },
        }

        with (
            patch.object(
                self.client, "capabilities",
                return_value=self.capabilities,
            ),
            patch.object(
                self.client, "request",
                return_value=(200, result),
            ),
        ):
            with self.assertRaises(DiscoveryError):
                self.client.lookup_alternative_account(
                    "admin@example.test",
                )

    def test_invalid_remote_identity_rejected(self):
        for remote_id in (
            "", " ", None, 42, "a" * 256, "a" + chr(0),
        ):
            with self.subTest(remote_id=remote_id):
                result = {
                    "status": "found",
                    "account": {
                        "id": remote_id,
                        "email": "admin@example.test",
                    },
                }

                with (
                    patch.object(
                        self.client, "capabilities",
                        return_value=self.capabilities,
                    ),
                    patch.object(
                        self.client, "request",
                        return_value=(200, result),
                    ),
                ):
                    with self.assertRaises(DiscoveryError):
                        self.client.lookup_alternative_account(
                            "admin@example.test",
                        )

    def test_malformed_responses_rejected(self):
        for result in (
            [],
            {},
            {"status": "found"},
            {"status": "protected"},
            {"status": "not_eligible", "account": {}},
            {"status": "found", "account": []},
            {**self.result, "extra": True},
        ):
            with self.subTest(result=result):
                with (
                    patch.object(
                        self.client, "capabilities",
                        return_value=self.capabilities,
                    ),
                    patch.object(
                        self.client, "request",
                        return_value=(200, result),
                    ),
                ):
                    with self.assertRaises(DiscoveryError):
                        self.client.lookup_alternative_account(
                            "admin@example.test",
                        )

    def test_failed_connector_identity_stops_lookup(self):
        with (
            patch.object(
                self.client, "capabilities",
                side_effect=DiscoveryError("Identity mismatch"),
            ),
            patch.object(self.client, "request") as request,
        ):
            with self.assertRaises(DiscoveryError):
                self.client.lookup_alternative_account(
                    "admin@example.test",
                )

            request.assert_not_called()
