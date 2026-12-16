from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from connector_adapter import SafgoAccountAdapter


@override_settings(
    CODVERTS_SAFGO_ACCOUNTS={
        "company_id": 1,
        "rotation_superuser_id": 3,
    },
    CODVERTS_CONNECTOR={},
)
class SafgoAdapterTests(SimpleTestCase):

    def user(self, **changes):
        values = {
            "pk": 3,
            "company_id": 1,
            "username": "System",
            "email": "codverts@gmail.com",
            "is_staff": True,
            "is_superuser": True,
            "is_active": True,
        }
        values.update(changes)
        return SimpleNamespace(**values)

    def test_discovery_scope(self):
        adapter = SafgoAccountAdapter()

        with patch("connector_adapter.get_user_model") as model:
            adapter.accounts()

            model.return_value.objects.filter.assert_called_once_with(
                pk=3,
                company_id=1,
                email__iexact="codverts@gmail.com",
                is_staff=True,
                is_superuser=True,
            )

    def test_designated_administrator(self):
        adapter = SafgoAccountAdapter()

        self.assertTrue(adapter.is_rotation_account(self.user()))
        self.assertFalse(adapter.is_protected(self.user()))
        self.assertTrue(adapter.is_privileged(self.user()))

    def test_other_accounts_are_protected(self):
        adapter = SafgoAccountAdapter()

        for changes in (
            {"pk": 4},
            {"company_id": 2},
            {"email": "other@example.com"},
            {"is_staff": False},
            {"is_superuser": False},
        ):
            with self.subTest(changes=changes):
                user = self.user(**changes)
                self.assertFalse(adapter.is_rotation_account(user))
                self.assertTrue(adapter.is_protected(user))

    def test_email_is_case_insensitive(self):
        adapter = SafgoAccountAdapter()

        self.assertTrue(
            adapter.is_rotation_account(
                self.user(email="Codverts@Gmail.com")
            )
        )

    def test_discovery_only_disables_rotation(self):
        adapter = SafgoAccountAdapter()

        self.assertTrue(adapter.discovery_only)

        with patch("connector_adapter.get_user_model") as model:
            adapter.reset_admins()
            model.return_value.objects.none.assert_called_once()

    def test_staff_access_is_disabled(self):
        adapter = SafgoAccountAdapter()

        with patch("connector_adapter.get_user_model") as model:
            adapter.staff_access_accounts()
            model.return_value.objects.none.assert_called_once()

    def test_invalid_configuration(self):
        for config in (
            {},
            {"company_id": True, "rotation_superuser_id": 3},
            {"company_id": 1, "rotation_superuser_id": 0},
            {"company_id": 1, "rotation_superuser_id": True},
            {
                "company_id": 1,
                "rotation_superuser_id": 3,
                "discovery_only": "false",
            },
        ):
            with self.subTest(config=config):
                with override_settings(CODVERTS_SAFGO_ACCOUNTS=config):
                    with self.assertRaises(ImproperlyConfigured):
                        SafgoAccountAdapter()

    def test_discovery_only_rejects_write_configuration(self):
        for flag in (
            "reset_keys",
            "enable_direct_password_reset",
            "enable_reset_operations",
            "enable_staff_access",
        ):
            with self.subTest(flag=flag):
                with override_settings(CODVERTS_CONNECTOR={flag: True}):
                    with self.assertRaises(ImproperlyConfigured):
                        SafgoAccountAdapter()

    @override_settings(
        CODVERTS_SAFGO_ACCOUNTS={
            "company_id": 1,
            "rotation_superuser_id": 3,
            "discovery_only": False,
        }
    )
    def test_rotation_queryset_requires_active_account(self):
        adapter = SafgoAccountAdapter()

        with patch.object(adapter, "accounts") as accounts:
            adapter.reset_admins()
            accounts.return_value.filter.assert_called_once_with(
                is_active=True
            )

    def test_search(self):
        adapter = SafgoAccountAdapter()
        queryset = Mock()
        queryset.filter.return_value = queryset

        self.assertIs(adapter.search(queryset, "System Codverts"), queryset)
        self.assertEqual(queryset.filter.call_count, 2)

    def test_account_identity_and_status(self):
        adapter = SafgoAccountAdapter()

        self.assertEqual(adapter.display_name(self.user()), "System")
        self.assertEqual(adapter.login(self.user()), "codverts@gmail.com")
        self.assertEqual(adapter.status(self.user()), "active")
        self.assertEqual(
            adapter.status(self.user(is_active=False)),
            "suspended",
        )

    @override_settings(CODVERTS_SAFGO_ACCOUNTS={
        "company_id": 1,
        "rotation_superuser_id": 3,
        "discovery_only": False,
        "email_lookup_user_ids": [5, 6],
    })
    def test_email_lookup_is_company_and_account_scoped(self):
        adapter = SafgoAccountAdapter()

        with patch("connector_adapter.get_user_model") as model:
            adapter.email_lookup_accounts()

            model.return_value.objects.filter.assert_called_once_with(
                company_id=1,
                pk__in=[3, 5, 6],
            )

    @override_settings(CODVERTS_SAFGO_ACCOUNTS={
        "company_id": 1,
        "rotation_superuser_id": 3,
        "discovery_only": False,
    })
    def test_default_lookup_scope(self):
        adapter = SafgoAccountAdapter()

        with patch("connector_adapter.get_user_model") as model:
            adapter.email_lookup_accounts()

            model.return_value.objects.filter.assert_called_once_with(
                company_id=1,
                pk__in=[3],
            )

    def test_invalid_email_lookup_configuration(self):
        for value in (None, True, "5", [0], [-1], [True], ["5"]):
            with self.subTest(value=value), override_settings(
                CODVERTS_SAFGO_ACCOUNTS={
                    "company_id": 1,
                    "rotation_superuser_id": 3,
                    "email_lookup_user_ids": value,
                }
            ):
                with self.assertRaises(ImproperlyConfigured):
                    SafgoAccountAdapter()

    @override_settings(CODVERTS_SAFGO_ACCOUNTS={
        "company_id": 1,
        "rotation_superuser_id": 3,
        "discovery_only": True,
        "email_lookup_user_ids": [5, 6],
    })
    def test_discovery_only_lookup_preserves_scope(self):
        adapter = SafgoAccountAdapter()

        with patch.object(adapter, "accounts") as accounts:
            self.assertIs(
                adapter.email_lookup_accounts(),
                accounts.return_value,
            )
            accounts.assert_called_once_with()

    @override_settings(CODVERTS_SAFGO_ACCOUNTS={
        "company_id": 1,
        "rotation_superuser_id": 3,
        "discovery_only": False,
        "email_lookup_user_ids": [5, 6],
    })
    def test_lookup_does_not_expand_rotation_permissions(self):
        adapter = SafgoAccountAdapter()

        self.assertTrue(
            adapter.is_protected(
                self.user(pk=5, email="admin@example.com")
            )
        )

        with patch.object(adapter, "accounts") as accounts:
            adapter.reset_admins()

            accounts.return_value.filter.assert_called_once_with(
                is_active=True,
            )


@override_settings(
    CODVERTS_SAFGO_ACCOUNTS={
        "company_id": 1,
        "rotation_superuser_id": 3,
        "discovery_only": False,
        "protected_user_ids": [4],
        "email_lookup_user_ids": [5, 6],
        "alternative_rotation_accounts": [
            {"user_id": 5, "email": "admin@example.test"},
        ],
    },
    CODVERTS_CONNECTOR={},
)
class SafgoAlternativeRotationTests(SimpleTestCase):
    def user(self, **changes):
        values = {
            "pk": 5,
            "company_id": 1,
            "email": "admin@example.test",
            "is_active": True,
            "is_staff": True,
            "is_superuser": True,
        }
        values.update(changes)
        return SimpleNamespace(**values)

    def test_authorized_account(self):
        adapter = SafgoAccountAdapter()

        self.assertTrue(
            adapter.is_alternative_rotation_account(self.user())
        )

        self.assertTrue(
            adapter.is_alternative_rotation_account(
                self.user(email="Admin@Example.test")
            )
        )

    def test_unauthorized_accounts(self):
        adapter = SafgoAccountAdapter()

        for changes in (
            {"pk": 3},
            {"pk": 4},
            {"pk": 6},
            {"pk": 99},
            {"company_id": 2},
            {"email": "other@example.test"},
            {"email": None},
            {"is_active": False},
            {"is_staff": False},
            {"is_superuser": False},
        ):
            with self.subTest(changes=changes):
                self.assertFalse(
                    adapter.is_alternative_rotation_account(
                        self.user(**changes)
                    )
                )

    def test_queryset_is_scoped(self):
        adapter = SafgoAccountAdapter()

        with patch("connector_adapter.get_user_model") as model:
            adapter.alternative_rotation_accounts()

            model.return_value.objects.filter.assert_called_once_with(
                company_id=1,
                pk__in=[5],
                is_active=True,
                is_staff=True,
                is_superuser=True,
            )

    def test_legacy_protection_remains_unchanged(self):
        adapter = SafgoAccountAdapter()

        self.assertTrue(adapter.is_protected(self.user()))
        self.assertFalse(adapter.is_rotation_account(self.user()))

        with patch.object(adapter, "accounts") as accounts:
            adapter.reset_admins()

            accounts.return_value.filter.assert_called_once_with(
                is_active=True,
            )

    def test_default_policy_denies_alternative_rotation(self):
        with override_settings(
            CODVERTS_SAFGO_ACCOUNTS={
                "company_id": 1,
                "rotation_superuser_id": 3,
                "discovery_only": False,
                "email_lookup_user_ids": [5],
            }
        ):
            adapter = SafgoAccountAdapter()

            self.assertFalse(
                adapter.is_alternative_rotation_account(self.user())
            )

    def test_invalid_policy_configuration(self):
        base = {
            "company_id": 1,
            "rotation_superuser_id": 3,
            "discovery_only": False,
            "protected_user_ids": [4],
            "email_lookup_user_ids": [4, 5],
            "alternative_rotation_accounts": [
                {"user_id": 5, "email": "admin@example.test"},
            ],
        }

        for changes in (
            {"protected_user_ids": []},
            {"protected_user_ids": [3]},
            {"protected_user_ids": [5]},
            {"protected_user_ids": [True]},
            {"protected_user_ids": None},
            {"discovery_only": True},
            {"email_lookup_user_ids": []},
        ):
            with self.subTest(changes=changes):
                with override_settings(
                    CODVERTS_SAFGO_ACCOUNTS=base | changes
                ):
                    with self.assertRaises(ImproperlyConfigured):
                        SafgoAccountAdapter()


    def test_identity_scope_includes_all_company_accounts(self):
        adapter = SafgoAccountAdapter()

        with patch("connector_adapter.get_user_model") as model:
            adapter.alternative_identity_accounts()

            model.return_value.objects.filter.assert_called_once_with(
                company_id=1,
            )
