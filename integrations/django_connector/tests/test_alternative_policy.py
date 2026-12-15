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


from types import SimpleNamespace
from unittest.mock import Mock

from codverts_connector.alternative_policy import eligible_alternative_admin


class AlternativeRuntimeEligibilityTests(SimpleTestCase):
    def setUp(self):
        self.user = SimpleNamespace(
            pk=10,
            email="admin@example.test",
            is_active=True,
            has_usable_password=Mock(return_value=True),
        )

        self.queryset = Mock()
        self.queryset.filter.return_value = self.queryset
        self.queryset.order_by.return_value = [self.user]
        self.queryset.select_for_update.return_value = self.queryset

        self.adapter = Mock()
        self.adapter.discovery_only = False
        self.adapter.alternative_identity_accounts.return_value = self.queryset
        self.adapter.is_alternative_rotation_account.return_value = True
        self.adapter.is_privileged.return_value = True

    def resolve(self, remote_id="10", email="admin@example.test", **options):
        return eligible_alternative_admin(
            self.adapter,
            remote_id,
            email,
            **options,
        )

    def test_authorized_identity(self):
        self.assertIs(self.resolve(), self.user)

    def test_normalized_email(self):
        self.assertIs(
            self.resolve(email=" Admin@Example.test "),
            self.user,
        )

    def test_wrong_remote_id(self):
        self.assertIsNone(self.resolve(remote_id="11"))

    def test_invalid_remote_id(self):
        for value in (None, 10, "", "x" * 256, "10\x00"):
            with self.subTest(value=value):
                self.assertIsNone(self.resolve(remote_id=value))

    def test_wrong_email(self):
        self.assertIsNone(
            self.resolve(email="other@example.test")
        )

    def test_invalid_email(self):
        self.assertIsNone(self.resolve(email="invalid"))

    def test_shared_email_rejected(self):
        self.assertIsNone(
            self.resolve(email="codverts@gmail.com")
        )

    def test_missing_account(self):
        self.queryset.order_by.return_value = []
        self.assertIsNone(self.resolve())

    def test_ambiguous_account(self):
        self.queryset.order_by.return_value = [
            self.user,
            SimpleNamespace(pk=11),
        ]
        self.assertIsNone(self.resolve())

    def test_inactive_account(self):
        self.user.is_active = False
        self.assertIsNone(self.resolve())

    def test_revoked_authorization(self):
        self.adapter.is_alternative_rotation_account.return_value = False
        self.assertIsNone(self.resolve())

    def test_unprivileged_account(self):
        self.adapter.is_privileged.return_value = False
        self.assertIsNone(self.resolve())

    def test_unusable_password(self):
        self.user.has_usable_password.return_value = False
        self.assertIsNone(self.resolve())

    def test_discovery_only(self):
        self.adapter.discovery_only = True
        self.assertIsNone(self.resolve())

        self.adapter.alternative_identity_accounts.assert_not_called()

    def test_unsupported_adapter(self):
        self.assertIsNone(
            eligible_alternative_admin(
                SimpleNamespace(discovery_only=False),
                "10",
                "admin@example.test",
            )
        )

    def test_execution_requests_row_lock(self):
        self.assertIs(
            self.resolve(lock=True),
            self.user,
        )

        self.queryset.select_for_update.assert_called_once_with()
