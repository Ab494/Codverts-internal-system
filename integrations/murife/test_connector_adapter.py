from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from connector_adapter import MurifeAccountAdapter, PRIVILEGED_FLAGS


@override_settings(CODVERTS_MURIFE_ACCOUNTS={"company_id": 42, "protected_user_ids": [7]})
class MurifeAdapterTests(SimpleTestCase):
    def user(self, **changes):
        values = dict.fromkeys(PRIVILEGED_FLAGS, False)
        values.update({
            "pk": 8, "company_id": 42, "email": "test@example.test", "is_active": True, "get_full_name": lambda: "",
            "groups": Mock(exists=Mock(return_value=False)), "user_permissions": Mock(exists=Mock(return_value=False)),
        })
        values.update(changes)
        return SimpleNamespace(**values)

    def test_company_scope_and_search(self):
        adapter = MurifeAccountAdapter()
        with patch("connector_adapter.get_user_model") as model:
            adapter.accounts()
            model.return_value.objects.filter.assert_called_once_with(company_id=42)
            model.return_value.objects.filter.return_value.prefetch_related.assert_called_once_with("groups", "user_permissions")
        queryset = Mock()
        queryset.filter.return_value = queryset
        self.assertIs(adapter.search(queryset, "Ada Example"), queryset)
        self.assertEqual(queryset.filter.call_count, 2)

    def test_policy_and_minimal_identity(self):
        adapter = MurifeAccountAdapter()
        ordinary = self.user()
        self.assertFalse(adapter.is_privileged(ordinary))
        self.assertFalse(adapter.is_protected(ordinary))
        self.assertTrue(adapter.is_privileged(self.user(manage_admins=True)))
        self.assertTrue(adapter.is_protected(self.user(pk=7)))
        self.assertTrue(adapter.is_protected(self.user(is_superuser=True)))
        self.assertEqual(adapter.display_name(ordinary), adapter.login(ordinary))
        self.assertEqual(adapter.status(self.user(is_active=False)), "suspended")

    def test_missing_or_invalid_policy_fails_closed(self):
        for config in ({}, {"company_id": 42, "protected_user_ids": []},
                       {"company_id": True, "protected_user_ids": [7]},
                       {"company_id": 42, "protected_user_ids": [7], "rotation_superuser_id": 7},
                       {"company_id": 42, "protected_user_ids": [7], "rotation_superuser_id": True}):
            with self.subTest(config=config), override_settings(CODVERTS_MURIFE_ACCOUNTS=config):
                with self.assertRaises(ImproperlyConfigured):
                    MurifeAccountAdapter()

    @override_settings(CODVERTS_MURIFE_ACCOUNTS={"company_id": 42, "protected_user_ids": [7], "rotation_superuser_id": 8})
    def test_only_designated_super_admin_can_rotate(self):
        adapter = MurifeAccountAdapter()
        target = {"email": "Codverts@gmail.com", "is_staff": True, "is_superuser": True}
        self.assertFalse(adapter.is_protected(self.user(**target)))
        for overrides in ({"pk": 7}, {"pk": 9}, {"company_id": 9}, {"is_staff": False}, {"email": "other@example.test"}):
            with self.subTest(overrides=overrides):
                self.assertTrue(adapter.is_protected(self.user(**(target | overrides))))
        with patch("connector_adapter.get_user_model") as model:
            staff = model.return_value.objects.filter.return_value
            adapter.reset_admins()
            staff.filter.assert_called_once_with(pk=8, email__iexact="codverts@gmail.com", is_superuser=True)

    @override_settings(
        CODVERTS_MURIFE_ACCOUNTS={
            "company_id": 42, "protected_user_ids": [], "rotation_superuser_id": 8, "discovery_only": True,
        },
        CODVERTS_CONNECTOR={},
    )
    def test_discovery_only_lists_only_the_designated_admin_and_rejects_write_configuration(self):
        with patch("connector_adapter.get_user_model") as model:
            MurifeAccountAdapter().accounts()
            company = model.return_value.objects.filter.return_value
            company.filter.assert_called_once_with(
                pk=8, email__iexact="codverts@gmail.com", is_staff=True, is_superuser=True,
            )
        for option in ("reset_keys", "enable_direct_password_reset", "enable_reset_operations", "enable_staff_access"):
            with self.subTest(option=option), override_settings(CODVERTS_CONNECTOR={option: True}):
                with self.assertRaises(ImproperlyConfigured):
                    MurifeAccountAdapter()

    @override_settings(CODVERTS_MURIFE_ACCOUNTS={
        "company_id": 42,
        "protected_user_ids": [7],
        "rotation_superuser_id": 8,
        "email_lookup_user_ids": [10, 11],
    })
    def test_email_lookup_is_company_and_account_scoped(self):
        adapter = MurifeAccountAdapter()

        with patch("connector_adapter.get_user_model") as model:
            adapter.email_lookup_accounts()

            model.return_value.objects.filter.assert_called_once_with(
                company_id=42,
                pk__in=[8, 10, 11],
            )

    def test_email_lookup_without_authorized_accounts(self):
        adapter = MurifeAccountAdapter()

        with patch("connector_adapter.get_user_model") as model:
            adapter.email_lookup_accounts()

            model.return_value.objects.filter.assert_called_once_with(
                company_id=42,
                pk__in=[],
            )

    def test_invalid_email_lookup_configuration(self):
        for value in (None, True, "10", [0], [-1], [True], ["10"]):
            with self.subTest(value=value), override_settings(
                CODVERTS_MURIFE_ACCOUNTS={
                    "company_id": 42,
                    "protected_user_ids": [7],
                    "email_lookup_user_ids": value,
                }
            ):
                with self.assertRaises(ImproperlyConfigured):
                    MurifeAccountAdapter()

    @override_settings(
        CODVERTS_MURIFE_ACCOUNTS={
            "company_id": 42,
            "protected_user_ids": [],
            "rotation_superuser_id": 8,
            "discovery_only": True,
            "email_lookup_user_ids": [10, 11],
        },
        CODVERTS_CONNECTOR={},
    )
    def test_discovery_only_lookup_preserves_existing_scope(self):
        adapter = MurifeAccountAdapter()

        with patch.object(adapter, "accounts") as accounts:
            self.assertIs(
                adapter.email_lookup_accounts(),
                accounts.return_value,
            )
            accounts.assert_called_once_with()

    @override_settings(CODVERTS_MURIFE_ACCOUNTS={
        "company_id": 42,
        "protected_user_ids": [7],
        "rotation_superuser_id": 8,
        "email_lookup_user_ids": [10, 11],
    })
    def test_email_lookup_does_not_expand_reset_permissions(self):
        adapter = MurifeAccountAdapter()

        with patch("connector_adapter.get_user_model") as model:
            staff = model.return_value.objects.filter.return_value

            adapter.reset_admins()

            staff.filter.assert_called_once_with(
                pk=8,
                email__iexact="codverts@gmail.com",
                is_superuser=True,
            )


@override_settings(
    CODVERTS_MURIFE_ACCOUNTS={
        "company_id": 42,
        "protected_user_ids": [7],
        "rotation_superuser_id": 8,
        "email_lookup_user_ids": [10, 11],
        "alternative_rotation_accounts": [
            {"user_id": 10, "email": "admin@example.test"},
        ],
    },
    CODVERTS_CONNECTOR={},
)
class MurifeAlternativeRotationTests(SimpleTestCase):
    def user(self, **changes):
        values = {
            "pk": 10,
            "company_id": 42,
            "email": "admin@example.test",
            "is_active": True,
            "is_staff": True,
            "is_superuser": True,
        }
        values.update(changes)
        return SimpleNamespace(**values)

    def test_explicitly_authorized_account(self):
        adapter = MurifeAccountAdapter()

        self.assertTrue(
            adapter.is_alternative_rotation_account(self.user())
        )

    def test_case_insensitive_email(self):
        adapter = MurifeAccountAdapter()

        self.assertTrue(
            adapter.is_alternative_rotation_account(
                self.user(email="Admin@Example.test")
            )
        )

    def test_unauthorized_accounts(self):
        adapter = MurifeAccountAdapter()

        for changes in (
            {"pk": 7},
            {"pk": 8},
            {"pk": 11},
            {"pk": 99},
            {"company_id": 43},
            {"email": "other@example.test"},
            {"email": None},
            {"is_active": False},
            {"is_staff": False},
        ):
            with self.subTest(changes=changes):
                self.assertFalse(
                    adapter.is_alternative_rotation_account(
                        self.user(**changes)
                    )
                )

    def test_alternative_rotation_queryset_is_scoped(self):
        adapter = MurifeAccountAdapter()

        with patch("connector_adapter.get_user_model") as model:
            adapter.alternative_rotation_accounts()

            model.return_value.objects.filter.assert_called_once_with(
                company_id=42,
                pk__in=[10],
                is_active=True,
                is_staff=True,
            )

    def test_existing_protection_remains_unchanged(self):
        adapter = MurifeAccountAdapter()

        self.assertTrue(adapter.is_protected(self.user()))
        self.assertFalse(adapter.is_rotation_account(self.user()))

    def test_existing_reset_scope_remains_unchanged(self):
        adapter = MurifeAccountAdapter()

        with patch("connector_adapter.get_user_model") as model:
            adapter.reset_admins()

            staff = model.return_value.objects.filter.return_value

            staff.filter.assert_called_once_with(
                pk=8,
                email__iexact="codverts@gmail.com",
                is_superuser=True,
            )

    def test_default_policy_denies_alternative_rotation(self):
        with override_settings(
            CODVERTS_MURIFE_ACCOUNTS={
                "company_id": 42,
                "protected_user_ids": [7],
                "rotation_superuser_id": 8,
                "email_lookup_user_ids": [10],
            }
        ):
            adapter = MurifeAccountAdapter()

            self.assertEqual(adapter.alternative_rotation_policy, {})
            self.assertFalse(
                adapter.is_alternative_rotation_account(self.user())
            )

    def test_protected_account_configuration_rejected(self):
        with override_settings(
            CODVERTS_MURIFE_ACCOUNTS={
                "company_id": 42,
                "protected_user_ids": [7],
                "rotation_superuser_id": 8,
                "email_lookup_user_ids": [7],
                "alternative_rotation_accounts": [
                    {"user_id": 7, "email": "admin@example.test"},
                ],
            }
        ):
            with self.assertRaises(ImproperlyConfigured):
                MurifeAccountAdapter()

    def test_discovery_only_configuration_rejected(self):
        with override_settings(
            CODVERTS_MURIFE_ACCOUNTS={
                "company_id": 42,
                "protected_user_ids": [7],
                "rotation_superuser_id": 8,
                "discovery_only": True,
                "email_lookup_user_ids": [10],
                "alternative_rotation_accounts": [
                    {"user_id": 10, "email": "admin@example.test"},
                ],
            }
        ):
            with self.assertRaises(ImproperlyConfigured):
                MurifeAccountAdapter()


    def test_identity_scope_includes_all_company_accounts(self):
        adapter = MurifeAccountAdapter()

        with patch("connector_adapter.get_user_model") as model:
            adapter.alternative_identity_accounts()

            model.return_value.objects.filter.assert_called_once_with(
                company_id=42,
            )
