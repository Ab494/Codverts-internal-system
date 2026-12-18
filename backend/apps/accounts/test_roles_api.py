from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.audit.models import AuditLog

from .catalogue import all_codes
from .models import Role, RolePermission

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
ROLES = "/api/v1/roles/"


class RolesApiTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.admin = User.objects.create_superuser(email="root@test.local", password="x")
        self.api.force_authenticate(user=self.admin)

    def post(self, url, data=None):
        return self.api.post(url, data or {}, format="json", **H)

    def patch(self, url, data):
        return self.api.patch(url, data, format="json", **H)

    def make_role(self, name="Auditor", codes=("tasks.access",)):
        r = self.post(ROLES, {"name": name, "description": "d", "permission_codes": list(codes)})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def test_list_shows_permissions(self):
        r = self.api.get(ROLES, **H)
        self.assertEqual(r.status_code, 200, r.content)
        dev = next(x for x in r.json()["results"] if x["slug"] == "developer")
        self.assertIn("technical.access", dev["permissions"])
        self.assertNotIn("technical.reveal_passwords", dev["permissions"])

    def test_user_without_administration_is_refused(self):
        plain = User.objects.create_user(email="plain@test.local", password="x")
        self.api.force_authenticate(user=plain)
        self.assertEqual(self.api.get(ROLES, **H).status_code, 403)
        self.assertEqual(self.post(ROLES, {"name": "X"}).status_code, 403)

    def test_create_role_with_codes(self):
        role = self.make_role("Auditor", ["tasks.access", "technical.reveal_passwords"])
        self.assertEqual(role["permissions"], ["tasks.access", "technical.reveal_passwords"])
        self.assertEqual(role["slug"], "auditor")
        self.assertFalse(role["is_system"])

    def test_unknown_and_old_codes_are_rejected(self):
        for bad in ("tasks.fly", "tasks.view"):
            r = self.post(ROLES, {"name": "Bad", "permission_codes": [bad]})
            self.assertEqual(r.status_code, 400, bad)
        self.assertFalse(Role.objects.filter(name="Bad").exists())

    def test_update_codes_and_audit_entry(self):
        role = self.make_role("Auditor", ["tasks.access"])
        r = self.patch(f"{ROLES}{role['id']}/", {"permission_codes": ["tasks.access", "clients.access"]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["permissions"], ["clients.access", "tasks.access"])
        log = AuditLog.objects.filter(
            model_label="accounts.Role", object_id=str(role["id"]), changes__permissions__isnull=False
        ).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.changes["permissions"], {"added": ["clients.access"], "removed": []})
        self.assertEqual(log.actor_id, self.admin.id)

    def test_protected_roles_cannot_change_or_go(self):
        for slug in ("super-admin", "administrator"):
            role = Role.objects.get(slug=slug)
            self.assertEqual(self.patch(f"{ROLES}{role.id}/", {"permission_codes": []}).status_code, 403)
            self.assertEqual(self.api.delete(f"{ROLES}{role.id}/", **H).status_code, 403)
            from apps.accounts.catalogue import SENSITIVE_CODES

            account_management_codes = {
            code for code in all_codes()
            if code.startswith("account_management.")
        }

        expected = (
            set(all_codes()) - SENSITIVE_CODES
        ) | account_management_codes

        self.assertEqual(
            set(role.grants.values_list("code", flat=True)),
            expected,
        )

    def test_system_role_keeps_its_name_and_cannot_be_deleted(self):
        dev = Role.objects.get(slug="developer")
        self.assertEqual(self.patch(f"{ROLES}{dev.id}/", {"name": "Coder"}).status_code, 400)
        self.assertEqual(self.api.delete(f"{ROLES}{dev.id}/", **H).status_code, 400)
        r = self.patch(f"{ROLES}{dev.id}/", {"permission_codes": ["tasks.access"]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["permissions"], ["tasks.access"])

    def test_role_with_users_cannot_be_deleted(self):
        role = self.make_role("Temp", ["tasks.access"])
        user = User.objects.create_user(email="u@test.local", password="x")
        user.roles.add(role["id"])
        self.assertEqual(self.api.delete(f"{ROLES}{role['id']}/", **H).status_code, 400)
        user.roles.clear()
        self.assertEqual(self.api.delete(f"{ROLES}{role['id']}/", **H).status_code, 204)

    def test_lockout_guard_blocks_removing_the_last_admin_path(self):
        admins = Role.objects.create(name="Admins")
        for code in ("administration.access_roles", "administration.edit_role_permissions"):
            RolePermission.objects.create(role=admins, code=code)
        actor = User.objects.create_user(email="boss@test.local", password="x")
        actor.roles.add(admins)
        self.admin.is_active = False
        self.admin.save()
        self.api.force_authenticate(user=actor)
        r = self.patch(f"{ROLES}{admins.id}/", {"permission_codes": ["administration.access_roles"]})
        self.assertEqual(r.status_code, 400, r.content)
        self.assertIn("nobody able to manage", r.content.decode())
        self.assertTrue(admins.grants.filter(code="administration.edit_role_permissions").exists())
        self.admin.is_active = True
        self.admin.save()
        r = self.patch(f"{ROLES}{admins.id}/", {"permission_codes": ["administration.access_roles"]})
        self.assertEqual(r.status_code, 200, r.content)

    def test_catalogue_lists_every_group(self):
        r = self.api.get(f"{ROLES}catalogue/", **H)
        self.assertEqual(r.status_code, 200, r.content)
        mods = {m["module"]: m for m in r.json()}
        self.assertEqual(len(mods), 14)
        self.assertEqual(sum(len(m["actions"]) for m in mods.values()), len(all_codes()))
        codes = [a["code"] for a in mods["technical"]["actions"]]
        self.assertIn("technical.reveal_passwords", codes)
        self.assertIn("handover", mods)
