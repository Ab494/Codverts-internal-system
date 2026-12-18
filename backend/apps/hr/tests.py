from django.test import TestCase

from apps.accounts.catalogue import SENSITIVE_CODES, all_codes
from apps.accounts.models import Role, RolePermission


class GrantMigrationTests(TestCase):
    def codes(self, slug):
        return set(Role.objects.get(slug=slug).grants.values_list("code", flat=True))

    def test_hr_holds_default_people_codes_and_no_payroll_code(self):
        people = {c for c in all_codes() if c.startswith("people.")}
        restricted = {
            "people.view_personal_details",
            "people.manage_personal_details",
            "people.view_next_of_kin",
            "people.manage_next_of_kin",
        }
        granted = self.codes("hr")

        self.assertTrue(restricted <= people)
        self.assertTrue(restricted <= SENSITIVE_CODES)
        self.assertSetEqual(
            {c for c in granted if c.startswith("people.")},
            people - restricted,
        )
        self.assertFalse({c for c in granted if c.startswith("payroll.")})

    def test_personal_and_kin_permissions_require_explicit_grants(self):
        restricted = {
            "people.view_personal_details",
            "people.manage_personal_details",
            "people.view_next_of_kin",
            "people.manage_next_of_kin",
        }
        self.assertFalse(
            RolePermission.objects.filter(code__in=restricted).exists()
        )

    def test_full_access_roles_hold_no_sensitive_people_code(self):
        sensitive_people = {c for c in SENSITIVE_CODES if c.startswith("people.")}
        for slug in ("administrator", "super-admin"):
            granted = self.codes(slug)
            self.assertFalse(granted & sensitive_people)
            self.assertTrue({"people.access", "people.hire"} <= granted)

    def test_nobody_is_granted_a_payroll_code_by_default(self):
        self.assertFalse(RolePermission.objects.filter(code__startswith="payroll.").exists())
