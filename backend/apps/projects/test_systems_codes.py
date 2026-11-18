from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role, RolePermission
from apps.clients.models import Client

from .models import Project

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
MISSING = 999999


def user_with(codes, email):
    role = Role.objects.create(name=f"Role {email}")
    for code in codes:
        RolePermission.objects.create(role=role, code=code)
    user = User.objects.create_user(email=email, password="x")
    user.roles.add(role)
    return user


class SystemsCodeTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="Safgo", client=Client.objects.create(name="Safgo Ltd"))
        self.n = 0

    def status(self, codes, method, url, data=None):
        self.n += 1
        self.api.force_authenticate(user=user_with(codes, f"u{self.n}@test.local"))
        return getattr(self.api, method)(url, data or {}, format="json", **H).status_code

    def allowed(self, codes, method, url, data=None):
        self.assertNotEqual(self.status(codes, method, url, data), 403, (codes, method, url))

    def denied(self, codes, method, url, data=None):
        self.assertEqual(self.status(codes, method, url, data), 403, (codes, method, url))

    def test_system_record(self):
        url = f"/api/v1/projects/{MISSING}/"
        self.allowed(["systems.add_system"], "post", "/api/v1/projects/", {"name": "N"})
        self.denied(["systems.edit_details"], "post", "/api/v1/projects/", {"name": "N"})
        self.allowed(["systems.edit_details"], "patch", url, {"name": "X"})
        self.allowed(["systems.edit_requirements"], "patch", url, {"name": "X"})
        self.denied(["systems.add_system"], "patch", url, {"name": "X"})
        self.allowed(["systems.delete_system"], "delete", url)
        self.denied(["systems.edit_details"], "delete", url)

    def test_team(self):
        url = "/api/v1/project-members/"
        self.allowed(["systems.assign_team"], "post", url, {"project": self.project.id})
        self.denied(["systems.edit_details"], "post", url, {"project": self.project.id})
        self.allowed(["systems.assign_team"], "delete", f"{url}{MISSING}/")
        self.denied(["systems.add_phases"], "delete", f"{url}{MISSING}/")

    def test_phases(self):
        url = "/api/v1/phases/"
        self.allowed(["systems.add_phases"], "post", url, {"project": self.project.id, "name": "P"})
        self.denied(["systems.edit_phases"], "post", url, {"project": self.project.id, "name": "P"})
        self.allowed(["systems.edit_phases"], "patch", f"{url}{MISSING}/", {"name": "Q"})
        self.denied(["systems.add_phases"], "patch", f"{url}{MISSING}/", {"name": "Q"})
        self.allowed(["systems.delete_phases"], "delete", f"{url}{MISSING}/")
        self.denied(["systems.edit_phases"], "delete", f"{url}{MISSING}/")

    def test_modules_and_deployments(self):
        mods, deps = "/api/v1/system-modules/", "/api/v1/system-deployments/"
        self.allowed(["systems.add_modules"], "post", mods, {"project": self.project.id, "name": "M"})
        self.denied(["systems.edit_modules"], "post", mods, {"project": self.project.id, "name": "M"})
        self.allowed(["systems.edit_modules"], "patch", f"{mods}{MISSING}/", {"name": "N"})
        self.denied(["systems.add_modules"], "patch", f"{mods}{MISSING}/", {"name": "N"})
        self.allowed(["systems.add_deployments"], "post", deps, {"project": self.project.id})
        self.denied(["systems.edit_deployments"], "post", deps, {"project": self.project.id})
        self.allowed(["systems.edit_deployments"], "patch", f"{deps}{MISSING}/", {"status": "live"})
        self.denied(["systems.add_deployments"], "patch", f"{deps}{MISSING}/", {"status": "live"})

    def test_tasks(self):
        url = "/api/v1/tasks/"
        self.allowed(["tasks.add_task"], "post", url, {"project": self.project.id, "title": "T"})
        self.denied(["tasks.edit_task"], "post", url, {"project": self.project.id, "title": "T"})
        self.allowed(["tasks.delete_task"], "delete", f"{url}{MISSING}/")
        self.denied(["tasks.add_task"], "delete", f"{url}{MISSING}/")

    def test_task_meta_follows_add_task(self):
        self.api.force_authenticate(user=user_with(["tasks.access", "tasks.add_task"], "m1@test.local"))
        self.assertTrue(self.api.get("/api/v1/tasks/meta/", **H).json()["can_create"])
        self.api.force_authenticate(user=user_with(["tasks.access", "tasks.edit_task"], "m2@test.local"))
        self.assertFalse(self.api.get("/api/v1/tasks/meta/", **H).json()["can_create"])
