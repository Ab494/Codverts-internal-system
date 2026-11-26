from django.test import TestCase
from rest_framework.test import APIRequestFactory

from .catalogue import CATALOGUE, DERIVE, LEGACY_CODES, SENSITIVE_CODES, all_codes
from .models import Role, RolePermission, User
from .permissions import ModuleRolePermission, can_read_module, has_code, modules_for


def make_user(email, *role_slugs, superuser=False):
    user = User.objects.create(
        email=email, first_name="Test", last_name=email.split("@")[0], is_superuser=superuser
    )
    for slug in role_slugs:
        role, _ = Role.objects.get_or_create(slug=slug, defaults={"name": slug})
        user.roles.add(role)
    return user


def give(user, *codes):
    role = Role.objects.create(name=f"Test role {user.pk}")
    for code in codes:
        RolePermission.objects.create(role=role, code=code)
    user.roles.add(role)
    return User.objects.get(pk=user.pk)


class FakeView:
    def __init__(self, module, action_codes, action="list"):
        self.module = module
        self.action_codes = action_codes
        self.action = action


def allowed(user, view):
    request = APIRequestFactory().get("/")
    request.user = user
    return ModuleRolePermission().has_permission(request, view)


class PeoplePayrollCodeTests(TestCase):
    def test_new_groups_are_in_the_catalogue(self):
        modules = {module for module, _, _ in CATALOGUE}
        self.assertIn("people", modules)
        self.assertIn("payroll", modules)

    def test_old_style_codes_exist_and_derive_from_real_codes(self):
        for old in ("people.view", "people.edit", "payroll.view", "payroll.edit"):
            self.assertIn(old, LEGACY_CODES)
            self.assertIn(old, DERIVE)
            for new in DERIVE[old]:
                self.assertIn(new, all_codes())

    def test_every_payroll_code_is_sensitive(self):
        payroll = {c for c in all_codes() if c.startswith("payroll.")}
        self.assertTrue(payroll)
        self.assertTrue(payroll <= SENSITIVE_CODES)

    def test_sensitive_codes_are_real_codes(self):
        self.assertFalse(SENSITIVE_CODES - set(all_codes()) - set(LEGACY_CODES))

    def test_administrator_has_people_but_not_salary_or_id_codes(self):
        admin = make_user("admin@x.test", "administrator")
        self.assertTrue(has_code(admin, "people.access"))
        self.assertTrue(has_code(admin, "people.hire"))
        self.assertFalse(has_code(admin, "payroll.view_salaries"))
        self.assertFalse(has_code(admin, "people.view_sensitive_ids"))
        self.assertFalse(has_code(admin, "people.view_discipline"))
        self.assertTrue(can_read_module(admin, "people"))
        self.assertFalse(can_read_module(admin, "payroll"))
        self.assertNotIn("payroll", modules_for(admin))

    def test_superuser_keeps_everything(self):
        dev = make_user("dev@x.test", superuser=True)
        self.assertTrue(has_code(dev, "payroll.view_salaries"))
        self.assertTrue(can_read_module(dev, "payroll"))

    def test_a_role_given_on_purpose_grants_salary_access(self):
        admin = make_user("admin2@x.test", "administrator")
        admin = give(admin, "payroll.access", "payroll.view_salaries")
        self.assertTrue(has_code(admin, "payroll.view_salaries"))
        self.assertTrue(can_read_module(admin, "payroll"))

    def test_payroll_endpoint_is_not_opened_by_a_full_access_role(self):
        view = FakeView("payroll", {"list": "payroll.view_salaries"})
        admin = make_user("admin3@x.test", "administrator")
        self.assertFalse(allowed(admin, view))
        admin = give(admin, "payroll.view_salaries")
        self.assertTrue(allowed(admin, view))
        self.assertTrue(allowed(make_user("dev2@x.test", superuser=True), view))

    def test_payroll_module_without_specific_codes_is_closed_to_administrators(self):
        admin = make_user("admin4@x.test", "administrator")
        self.assertFalse(allowed(admin, FakeView("payroll", {})))

    def test_people_endpoints_stay_open_unless_the_code_is_sensitive(self):
        admin = make_user("admin5@x.test", "administrator")
        self.assertTrue(allowed(admin, FakeView("people", {"list": "people.view_records"})))
        self.assertFalse(allowed(admin, FakeView("people", {"list": "people.view_sensitive_ids"})))

    def test_a_user_without_the_code_is_denied(self):
        nobody = make_user("nobody@x.test")
        self.assertFalse(allowed(nobody, FakeView("people", {"list": "people.view_records"})))