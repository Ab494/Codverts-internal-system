from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.accounts.models import Role
from apps.clients.models import Client
from apps.projects.models import Project

User = get_user_model()


def make_user(email, role_slug):
    user = User.objects.create_user(email=email, password="Passw0rd!x", first_name="T", last_name="User")
    role, _ = Role.objects.get_or_create(slug=role_slug, defaults={"name": role_slug})
    user.roles.add(role)
    return user


class SystemApiTests(APITestCase):
    def setUp(self):
        self.pm = make_user("pm@example.com", "project-manager")
        self.fin = make_user("fin@example.com", "finance")
        self.hr = make_user("hr@example.com", "hr")
        self.acme = Client.objects.create(name="Acme")

    def test_manager_builds_a_system_with_module_and_deployment(self):
        self.client.force_authenticate(self.pm)
        res = self.client.post("/api/v1/systems/", {"name": "Watupos", "kind": "saas"}, format="json")
        self.assertEqual(res.status_code, 201)
        sid = res.data["id"]
        Project.objects.create(name="Watupos build", client=self.acme, system_id=sid, kind="saas")
        res = self.client.post("/api/v1/system-modules/", {"system": sid, "name": "POS"}, format="json")
        self.assertEqual(res.status_code, 201)
        res = self.client.post(
            "/api/v1/system-deployments/",
            {"system": sid, "client": self.acme.id, "plan": "Basic", "monthly_price": "5000.00"},
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        row = self.client.get("/api/v1/systems/").data["results"][0]
        self.assertEqual(row["module_count"], 1)
        self.assertEqual(row["deployment_count"], 1)

    def test_finance_can_read_but_not_write(self):
        self.client.force_authenticate(self.fin)
        self.assertEqual(self.client.get("/api/v1/systems/").status_code, 200)
        self.assertEqual(self.client.post("/api/v1/systems/", {"name": "X"}, format="json").status_code, 403)

    def test_role_without_access_is_denied(self):
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.get("/api/v1/systems/").status_code, 403)

    def test_plan_on_custom_system_is_rejected(self):
        self.client.force_authenticate(self.pm)
        sid = self.client.post("/api/v1/systems/", {"name": "Bespoke", "kind": "custom"}, format="json").data["id"]
        Project.objects.create(name="Bespoke build", client=self.acme, system_id=sid)
        res = self.client.post(
            "/api/v1/system-deployments/", {"system": sid, "client": self.acme.id, "plan": "Pro"}, format="json"
        )
        self.assertEqual(res.status_code, 400)

    def test_systems_cannot_be_deleted(self):
        self.client.force_authenticate(self.pm)
        sid = self.client.post("/api/v1/systems/", {"name": "Keep"}, format="json").data["id"]
        self.assertEqual(self.client.delete(f"/api/v1/systems/{sid}/").status_code, 405)
