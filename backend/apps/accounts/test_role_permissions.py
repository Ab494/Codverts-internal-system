import importlib

from django.apps import apps as django_apps
from django.test import TestCase

from .catalogue import DERIVE, FORWARD, LEGACY_CODES, MODULE_ACTIONS, all_codes, derive_legacy
from .models import Role, RolePermission
from .permissions import FULL_ACCESS_ROLES, MODULE_ACCESS

CONVERT = importlib.import_module("apps.accounts.migrations.0005_new_permission_codes")


class CatalogueTests(TestCase):
    def test_codes_are_unique_and_never_collide_with_old_codes(self):
        codes = all_codes()
        self.assertEqual(len(codes), len(set(codes)))
        self.assertFalse(set(codes) & set(LEGACY_CODES))

    def test_every_old_code_has_a_mapping_and_every_new_code_is_reachable(self):
        self.assertEqual(set(DERIVE), set(LEGACY_CODES))
        # Salary and sensitive-ID codes are deliberately not reachable by conversion:
        # they are only ever assigned on purpose (plan decision D1).
        from apps.accounts.catalogue import SENSITIVE_CODES

        reachable = {c for v in FORWARD.values() for c in v}
        self.assertEqual(reachable | (SENSITIVE_CODES & set(all_codes())), set(all_codes()))
        # 0005 is a frozen snapshot: it covers every code that existed then, not later modules.
        converted = {c for v in CONVERT.FORWARD.values() for c in v}
        dropped = {
            "sales.access_leads", "sales.add_leads", "sales.edit_leads", "sales.delete_leads",
            "sales.access_opportunities", "sales.add_opportunities", "sales.edit_opportunities",
        }
        later = {"finance.approve_invoice", "finance.cancel_invoice"}  # added after 0005, granted by finance 0004
        self.assertEqual(
            converted - dropped,
            {
                c
                for c in all_codes()
                if not c.startswith(("meetings.", "people.", "payroll.", "account_management."))  # these modules came after 0005
                and c not in later
            },
        )


class RoleSeedParityTests(TestCase):
    def test_roles_exist(self):
        self.assertGreaterEqual(Role.objects.count(), 10)

    def test_every_role_matches_the_previous_rules(self):
        for role in Role.objects.all():
            granted = set(role.grants.values_list("code", flat=True))
            if role.slug in FULL_ACCESS_ROLES:
                # Every code except salary and sensitive-ID codes, which are assigned on purpose.
                from apps.accounts.catalogue import SENSITIVE_CODES

                account_management_codes = {
                    code for code in all_codes()
                    if code.startswith("account_management.")
                }

                expected = (
                    set(all_codes()) - SENSITIVE_CODES
                ) | account_management_codes

                self.assertEqual(granted, expected, role.slug)
                continue
            legacy = derive_legacy(granted)
            for module, rule in MODULE_ACCESS.items():
                self.assertEqual(
                    f"{module}.view" in legacy, role.slug in (rule["read"] | rule["write"]), f"{role.slug} {module} view"
                )
                for action in MODULE_ACTIONS[module]:
                    if action == "view":
                        continue
                    self.assertEqual(
                        f"{module}.{action}" in legacy, role.slug in rule["write"], f"{role.slug} {module} {action}"
                    )

    def test_account_management_migration_is_idempotent(self):
        migration = importlib.import_module(
            "apps.accounts.migrations.0008_account_management_permissions"
        )

        from django.db import connection
        from unittest.mock import Mock

        schema_editor = Mock(connection=connection)
        before = RolePermission.objects.count()

        migration.forward(django_apps, schema_editor)
        migration.forward(django_apps, schema_editor)

        self.assertEqual(RolePermission.objects.count(), before)

    def test_account_management_permissions_are_restricted(self):
        expected = {
            code for code in all_codes()
            if code.startswith("account_management.")
        }

        for role in Role.objects.all():
            granted = set(
                role.grants.filter(
                    code__startswith="account_management."
                ).values_list("code", flat=True)
            )

            if role.slug in FULL_ACCESS_ROLES and role.is_system:
                self.assertEqual(granted, expected, role.slug)
            else:
                self.assertFalse(granted, role.slug)

    def test_only_new_codes_are_stored_for_seeded_roles(self):
        valid = set(all_codes())
        for role in Role.objects.filter(is_system=True):
            for code in role.grants.values_list("code", flat=True):
                self.assertIn(code, valid)

    def test_conversion_is_idempotent(self):
        before = RolePermission.objects.count()
        CONVERT.forward(django_apps, None)
        self.assertEqual(RolePermission.objects.count(), before)

    def test_old_rows_are_converted_once(self):
        role = Role.objects.create(name="Legacy")
        RolePermission.objects.create(role=role, code="systems.edit")
        CONVERT.forward(django_apps, None)
        codes = set(role.grants.values_list("code", flat=True))
        self.assertEqual(codes, {"systems.edit_modules", "systems.edit_deployments"})
        CONVERT.forward(django_apps, None)
        self.assertEqual(set(role.grants.values_list("code", flat=True)), codes)

    def test_custom_role_starts_with_nothing(self):
        role = Role.objects.create(name="Intern")
        CONVERT.forward(django_apps, None)
        self.assertEqual(role.grants.count(), 0)
