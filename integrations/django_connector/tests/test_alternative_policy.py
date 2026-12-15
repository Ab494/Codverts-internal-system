from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from codverts_connector.alternative_policy import (
    validate_alternative_rotation_accounts,
)


class AlternativeRotationPolicyTests(SimpleTestCase):
    def validate(self, entries, **changes):
        options = {
            "protected_ids": [7],
            "rotation_user_id": 8,
            "lookup_ids": [7, 8, 10, 11],
            "discovery_only": False,
        }
        options.update(changes)

        return validate_alternative_rotation_accounts(
            entries, **options,
        )

    def test_empty_policy_denies_by_default(self):
        self.assertEqual(self.validate([]), {})

    def test_valid_explicit_accounts(self):
        self.assertEqual(
            self.validate([
                {"user_id": 10, "email": " Admin@Example.test "},
                {"user_id": 11, "email": "manager@example.test"},
            ]),
            {
                10: "admin@example.test",
                11: "manager@example.test",
            },
        )

    def test_invalid_configuration_types(self):
        for entries in (None, True, "invalid", {}, [10]):
            with self.subTest(entries=entries):
                with self.assertRaises(ImproperlyConfigured):
                    self.validate(entries)

    def test_invalid_account_ids(self):
        for user_id in (True, 0, -1, "10", None):
            with self.subTest(user_id=user_id):
                with self.assertRaises(ImproperlyConfigured):
                    self.validate([
                        {
                            "user_id": user_id,
                            "email": "admin@example.test",
                        },
                    ])

    def test_invalid_email_addresses(self):
        for email in (None, True, "", "invalid", "x" * 255):
            with self.subTest(email=email):
                with self.assertRaises(ImproperlyConfigured):
                    self.validate([
                        {"user_id": 10, "email": email},
                    ])

    def test_protected_account_rejected(self):
        with self.assertRaises(ImproperlyConfigured):
            self.validate([
                {"user_id": 7, "email": "admin@example.test"},
            ])

    def test_shared_account_id_rejected(self):
        with self.assertRaises(ImproperlyConfigured):
            self.validate([
                {"user_id": 8, "email": "admin@example.test"},
            ])

    def test_shared_email_rejected(self):
        with self.assertRaises(ImproperlyConfigured):
            self.validate([
                {"user_id": 10, "email": "Codverts@gmail.com"},
            ])

    def test_account_outside_lookup_scope_rejected(self):
        with self.assertRaises(ImproperlyConfigured):
            self.validate([
                {"user_id": 99, "email": "admin@example.test"},
            ])

    def test_duplicate_account_id_rejected(self):
        with self.assertRaises(ImproperlyConfigured):
            self.validate([
                {"user_id": 10, "email": "admin@example.test"},
                {"user_id": 10, "email": "other@example.test"},
            ])

    def test_duplicate_email_rejected(self):
        with self.assertRaises(ImproperlyConfigured):
            self.validate([
                {"user_id": 10, "email": "admin@example.test"},
                {"user_id": 11, "email": "Admin@example.test"},
            ])

    def test_discovery_only_rejects_rotation(self):
        with self.assertRaises(ImproperlyConfigured):
            self.validate(
                [{"user_id": 10, "email": "admin@example.test"}],
                discovery_only=True,
            )

    def test_discovery_only_accepts_empty_policy(self):
        self.assertEqual(
            self.validate([], discovery_only=True),
            {},
        )

    def test_unexpected_fields_rejected(self):
        with self.assertRaises(ImproperlyConfigured):
            self.validate([
                {
                    "user_id": 10,
                    "email": "admin@example.test",
                    "protected": False,
                },
            ])

    def test_missing_fields_rejected(self):
        with self.assertRaises(ImproperlyConfigured):
            self.validate([{"user_id": 10}])
