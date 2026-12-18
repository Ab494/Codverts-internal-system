from django.test import TestCase

from apps.accounts.catalogue import SENSITIVE_CODES, all_codes
from apps.accounts.models import Role, RolePermission, User
from apps.accounts.permissions import user_codes


EMPLOYMENT_CHANGE_CODES = {
    "people.submit_employment_changes",
    "people.approve_employment_changes",
    "people.view_employment_requests",
}
EXPLICIT_PEOPLE = EMPLOYMENT_CHANGE_CODES | {
    "people.view_personal_details",
    "people.manage_personal_details",
    "people.view_next_of_kin",
    "people.manage_next_of_kin",
}


class GrantMigrationTests(TestCase):
    def codes(self, slug):
        return set(Role.objects.get(slug=slug).grants.values_list("code", flat=True))

    def test_hr_holds_default_people_codes_and_no_payroll_code(self):
        people = {c for c in all_codes() if c.startswith("people.")}
        granted = self.codes("hr")

        self.assertTrue(EXPLICIT_PEOPLE <= people)
        self.assertTrue(EXPLICIT_PEOPLE <= SENSITIVE_CODES)
        self.assertSetEqual(
            {c for c in granted if c.startswith("people.")},
            people - EXPLICIT_PEOPLE,
        )
        self.assertFalse({c for c in granted if c.startswith("payroll.")})

    def test_restricted_people_permissions_require_explicit_grants(self):
        self.assertFalse(
            RolePermission.objects.filter(code__in=EXPLICIT_PEOPLE).exists()
        )

    def test_default_roles_cannot_implicitly_manage_employment_requests(self):
        for slug in ("hr", "administrator", "super-admin"):
            with self.subTest(slug=slug):
                user = User.objects.create(email=f"change-{slug}@example.test")
                user.roles.add(Role.objects.get(slug=slug))
                self.assertFalse(user_codes(user) & EMPLOYMENT_CHANGE_CODES)

    def test_employment_change_permissions_are_independent(self):
        for index, code in enumerate(sorted(EMPLOYMENT_CHANGE_CODES)):
            with self.subTest(code=code):
                role = Role.objects.create(name=f"Change operator {index}")
                user = User.objects.create(email=f"change-{index}@example.test")
                user.roles.add(role)
                RolePermission.objects.create(role=role, code=code)
                self.assertSetEqual(user_codes(user) & EMPLOYMENT_CHANGE_CODES, {code})

    def test_full_access_roles_hold_no_sensitive_people_code(self):
        sensitive_people = {c for c in SENSITIVE_CODES if c.startswith("people.")}
        for slug in ("administrator", "super-admin"):
            granted = self.codes(slug)
            self.assertFalse(granted & sensitive_people)
            self.assertTrue({"people.access", "people.hire"} <= granted)

    def test_nobody_is_granted_a_payroll_code_by_default(self):
        self.assertFalse(RolePermission.objects.filter(code__startswith="payroll.").exists())
