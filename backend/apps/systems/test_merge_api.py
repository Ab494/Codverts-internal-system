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


class MergedSystemApiTests(APITestCase):
    def setUp(self):
        self.pm = make_user("pm@example.com", "project-manager")
        self.root = User.objects.create_superuser(
            email="root@example.com", password="Passw0rd!x", first_name="Root", last_name="User"
        )
        self.acme = Client.objects.create(name="Acme")
        self.client.force_authenticate(self.pm)

    def post_module(self, **body):
        return self.client.post("/api/v1/system-modules/", body, format="json")

    def post_deployment(self, **body):
        return self.client.post("/api/v1/system-deployments/", body, format="json")

    def test_modules_and_deployments_belong_to_a_project(self):
        project = Project.objects.create(name="Safgo", client=self.acme)
        res = self.post_module(project=project.id, name="POS")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["project_name"], "Safgo")
        self.assertEqual(self.post_deployment(project=project.id, client=self.acme.id).status_code, 201)
        self.assertEqual(self.client.get(f"/api/v1/system-modules/?project={project.id}").data["count"], 1)
        detail = self.client.get(f"/api/v1/projects/{project.id}/").data
        self.assertEqual(detail["module_count"], 1)
        self.assertEqual(detail["deployment_count"], 1)

    def test_duplicate_module_name_in_a_project_is_rejected(self):
        project = Project.objects.create(name="Safgo", client=self.acme)
        self.assertEqual(self.post_module(project=project.id, name="POS").status_code, 201)
        self.assertEqual(self.post_module(project=project.id, name="pos").status_code, 400)

    def test_plan_and_price_only_on_saas_projects(self):
        custom = Project.objects.create(name="C", client=self.acme)
        saas = Project.objects.create(name="S", client=self.acme, kind="saas")
        extra = {"client": self.acme.id, "plan": "Basic", "monthly_price": "5000.00"}
        self.assertEqual(self.post_deployment(project=custom.id, **extra).status_code, 400)
        self.assertEqual(self.post_deployment(project=saas.id, **extra).status_code, 201)

    def test_saas_platform_needs_no_client_but_custom_does(self):
        res = self.client.post("/api/v1/projects/", {"name": "Platform", "kind": "saas"}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["client_name"], "")
        res = self.client.post("/api/v1/projects/", {"name": "Bespoke", "kind": "custom"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_dashboard_survives_a_project_without_a_client(self):
        Project.objects.create(name="Platform", kind="saas")
        self.client.force_authenticate(self.root)
        res = self.client.get("/api/v1/dashboard/summary/")
        self.assertEqual(res.status_code, 200)
        recent = res.data["projects"]["recent"]
        self.assertEqual(recent[0]["client_name"], "")

    def test_based_on_cannot_point_at_itself(self):
        project = Project.objects.create(name="A", client=self.acme)
        res = self.client.patch(f"/api/v1/projects/{project.id}/", {"based_on": project.id}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_an_extension_records_what_it_is_based_on(self):
        base = Project.objects.create(name="Safgo", client=self.acme)
        res = self.client.post(
            "/api/v1/projects/",
            {"name": "Safgo reports", "client": self.acme.id, "based_on": base.id},
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["based_on_name"], "Safgo")
