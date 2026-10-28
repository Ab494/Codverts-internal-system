from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.accounts.models import Role
from apps.clients.models import Client
from apps.projects.models import Project, Task

User = get_user_model()


def make_user(email, role_slug=None, **extra):
    user = User.objects.create_user(
        email=email, password="Passw0rd!x", first_name="T", last_name=email.split("@")[0], **extra
    )
    if role_slug:
        role, _ = Role.objects.get_or_create(slug=role_slug, defaults={"name": role_slug})
        user.roles.add(role)
    return user


class ProjectTaskCountTests(APITestCase):
    def setUp(self):
        client = Client.objects.create(name="Acme")
        self.project = Project.objects.create(name="P1", client=client)
        Task.objects.create(project=self.project, title="a", status="done")
        Task.objects.create(project=self.project, title="b", status="done")
        Task.objects.create(project=self.project, title="c", status="todo")

    def test_task_reader_sees_counts(self):
        self.client.force_authenticate(make_user("pm@example.com", "project-manager"))
        res = self.client.get(f"/api/v1/projects/{self.project.id}/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["task_total"], 3)
        self.assertEqual(res.data["task_done"], 2)

    def test_non_task_reader_gets_null(self):
        self.client.force_authenticate(make_user("fin@example.com", "finance"))
        res = self.client.get(f"/api/v1/projects/{self.project.id}/")
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.data["task_total"])
        self.assertIsNone(res.data["task_done"])
