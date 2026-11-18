from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Role, RolePermission

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
USERS, ROLES = "/api/v1/users/", "/api/v1/roles/"


def user_with(codes, email):
    role = Role.objects.create(name=f"Role {email}")
    for code in codes:
        RolePermission.objects.create(role=role, code=code)
    user = User.objects.create_user(email=email, password="x")
    user.roles.add(role)
    return user


class AdminCodeTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        User.objects.create_superuser(email="root@test.local", password="x")
        self.target = User.objects.create_user(email="target@test.local", password="x")
        self.role = Role.objects.create(name="Temp")
        self.n = 0

    def status(self, codes, method, url, data=None):
        self.n += 1
        self.api.force_authenticate(user=user_with(codes, f"u{self.n}@test.local"))
        return getattr(self.api, method)(url, data or {}, format="json", **H).status_code

    def test_users_read_and_create(self):
        self.assertEqual(self.status(["administration.access_users"], "get", USERS), 200)
        self.assertEqual(self.status(["administration.access_roles"], "get", USERS), 403)
        self.assertEqual(self.status(["administration.access_users"], "post", USERS, {}), 403)
        self.assertNotEqual(self.status(["administration.add_users"], "post", USERS, {}), 403)

    def test_toggle_users_only_changes_active(self):
        url = f"{USERS}{self.target.id}/"
        self.assertEqual(self.status(["administration.toggle_users"], "patch", url, {"is_active": False}), 200)
        self.assertEqual(self.status(["administration.toggle_users"], "patch", url, {"first_name": "X"}), 403)
        self.assertEqual(self.status(["administration.edit_users"], "patch", url, {"first_name": "X"}), 200)
        self.assertEqual(self.status(["administration.add_users"], "patch", url, {"first_name": "X"}), 403)

    def test_roles_read_create_delete(self):
        self.assertEqual(self.status(["administration.access_roles"], "get", ROLES), 200)
        self.assertEqual(self.status(["administration.access_roles"], "get", f"{ROLES}catalogue/"), 200)
        self.assertEqual(self.status(["administration.access_users"], "get", ROLES), 403)
        self.assertEqual(self.status(["administration.access_roles"], "post", ROLES, {"name": "A"}), 403)
        self.assertEqual(self.status(["administration.add_roles"], "post", ROLES, {"name": "A"}), 201)
        self.assertEqual(self.status(["administration.edit_role_names"], "delete", f"{ROLES}{self.role.id}/"), 403)
        self.assertEqual(self.status(["administration.delete_roles"], "delete", f"{ROLES}{self.role.id}/"), 204)

    def test_rename_and_permissions_are_separate(self):
        url = f"{ROLES}{self.role.id}/"
        self.assertEqual(self.status(["administration.edit_role_names"], "patch", url, {"name": "Renamed"}), 200)
        self.assertEqual(
            self.status(["administration.edit_role_names"], "patch", url, {"permission_codes": ["tasks.access"]}), 403
        )
        self.assertEqual(
            self.status(["administration.edit_role_permissions"], "patch", url, {"permission_codes": ["tasks.access"]}), 200
        )
        self.assertEqual(
            self.status(["administration.edit_role_permissions"], "patch", url, {"name": "Again"}), 403
        )
