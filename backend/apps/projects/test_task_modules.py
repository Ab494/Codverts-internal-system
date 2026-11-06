from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.accounts.models import Role
from apps.clients.models import Client
from apps.projects.models import Project
from apps.systems.models import Module

User = get_user_model()


class TaskModuleTests(APITestCase):
    def setUp(self):
        pm = User.objects.create_user(
            email="pm@example.com", password="Passw0rd!x", first_name="T", last_name="User"
        )
        role, _ = Role.objects.get_or_create(slug="project-manager", defaults={"name": "project-manager"})
        pm.roles.add(role)
        acme = Client.objects.create(name="Acme")
        self.p1 = Project.objects.create(name="P1", client=acme)
        self.p2 = Project.objects.create(name="P2", client=acme)
        self.client.force_authenticate(pm)

    def post_task(self, **extra):
        return self.client.post(
            "/api/v1/tasks/", {"project": self.p1.id, "title": "t", **extra}, format="json"
        )

    def test_module_of_the_same_project_is_accepted_without_any_system(self):
        module = Module.objects.create(project=self.p1, name="POS")
        res = self.post_task(module=module.id)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["module_name"], "POS")

    def test_module_of_another_project_is_rejected(self):
        module = Module.objects.create(project=self.p2, name="POS")
        self.assertEqual(self.post_task(module=module.id).status_code, 400)
