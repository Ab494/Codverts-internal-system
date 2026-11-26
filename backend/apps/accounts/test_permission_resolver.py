from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIRequestFactory

from .models import Role, RolePermission
from .permissions import (
    FULL_ACCESS_ROLES,
    MODULE_ACCESS,
    ModuleRolePermission,
    can_read_module,
    has_code,
)

User = get_user_model()


def allowed(user, module, method):
    view = type("V", (), {"module": module})()
    request = APIRequestFactory().generic(method, "/")
    request.user = user
    return ModuleRolePermission().has_permission(request, view)


class ResolverParityTests(TestCase):
    def test_every_role_gets_the_same_decisions_as_before(self):
        from apps.accounts.permissions import NO_BYPASS_MODULES

        for role in Role.objects.all():
            user = User.objects.create_user(email=f"{role.slug}@test.local", password="x")
            user.roles.add(role)
            full = role.slug in FULL_ACCESS_ROLES
            for module, rule in MODULE_ACCESS.items():
                bypass = full and module not in NO_BYPASS_MODULES
                can_read = bypass or role.slug in (rule["read"] | rule["write"])
                can_write = bypass or role.slug in rule["write"]
                self.assertEqual(can_read_module(user, module), can_read, f"{role.slug} {module} read")
                self.assertEqual(allowed(user, module, "GET"), can_read, f"{role.slug} {module} GET")
                for method in ("POST", "PATCH", "DELETE"):
                    self.assertEqual(allowed(user, module, method), can_write, f"{role.slug} {module} {method}")

    def test_superuser_can_do_everything(self):
        user = User.objects.create_superuser(email="root@test.local", password="x")
        self.assertTrue(has_code(user, "technical.reveal"))
        self.assertTrue(allowed(user, "finance", "DELETE"))

    def test_custom_role_gets_only_what_it_is_granted(self):
        role = Role.objects.create(name="Auditor")
        RolePermission.objects.create(role=role, code="tasks.view")
        RolePermission.objects.create(role=role, code="technical.reveal")
        user = User.objects.create_user(email="aud@test.local", password="x")
        user.roles.add(role)
        self.assertTrue(allowed(user, "tasks", "GET"))
        self.assertFalse(allowed(user, "tasks", "POST"))
        self.assertFalse(allowed(user, "clients", "GET"))
        self.assertTrue(has_code(user, "technical.reveal"))
        self.assertFalse(has_code(user, "technical.edit"))

    def test_edit_alone_still_lets_the_role_read(self):
        role = Role.objects.create(name="Editor only")
        RolePermission.objects.create(role=role, code="clients.edit")
        user = User.objects.create_user(email="ed@test.local", password="x")
        user.roles.add(role)
        self.assertTrue(can_read_module(user, "clients"))
        self.assertTrue(allowed(user, "clients", "PATCH"))
        self.assertFalse(allowed(user, "clients", "POST"))

    def test_user_without_roles_has_nothing(self):
        user = User.objects.create_user(email="none@test.local", password="x")
        self.assertFalse(can_read_module(user, "team"))
        self.assertFalse(allowed(user, "team", "GET"))
