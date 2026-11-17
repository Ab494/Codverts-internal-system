import importlib

from django.apps import apps as django_apps
from django.test import TestCase

from .catalogue import all_codes
from .models import Role, RolePermission
from .permissions import FULL_ACCESS_ROLES, MODULE_ACCESS

SEED = importlib.import_module("apps.accounts.migrations.0004_seed_role_permissions")


class RoleSeedParityTests(TestCase):
    def test_roles_exist(self):
        self.assertGreaterEqual(Role.objects.count(), 10)

    def test_every_role_matches_todays_rules(self):
        for role in Role.objects.all():
            granted = set(role.grants.values_list("code", flat=True))
            if role.slug in FULL_ACCESS_ROLES:
                self.assertEqual(granted, set(all_codes()), role.slug)
                continue
            for module, rule in MODULE_ACCESS.items():
                self.assertEqual(
                    f"{module}.view" in granted, role.slug in (rule["read"] | rule["write"]), f"{role.slug} {module} view"
                )
                self.assertEqual(
                    f"{module}.edit" in granted, role.slug in rule["write"], f"{role.slug} {module} edit"
                )

    def test_unknown_codes_are_never_granted(self):
        valid = set(all_codes())
        for code in RolePermission.objects.values_list("code", flat=True):
            self.assertIn(code, valid)

    def test_seed_is_idempotent(self):
        before = RolePermission.objects.count()
        SEED.forward(django_apps, None)
        self.assertEqual(RolePermission.objects.count(), before)

    def test_custom_role_starts_with_nothing(self):
        role = Role.objects.create(name="Intern")
        SEED.forward(django_apps, None)
        self.assertEqual(role.grants.count(), 0)
