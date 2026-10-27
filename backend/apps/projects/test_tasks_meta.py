from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.clients.models import Client

from .models import Project

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}


class TaskCapabilityTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="POS", client=Client.objects.create(name="Acme"))
        self.su = User.objects.create_superuser(email="root@test.local", password="x")
        role, _ = Role.objects.get_or_create(slug="developer", defaults={"name": "Developer"})
        self.dev = User.objects.create_user(email="dev@test.local", password="x")
        self.dev2 = User.objects.create_user(email="dev2@test.local", password="x")
        self.dev.roles.add(role)
        self.dev2.roles.add(role)

    def test_meta_reports_who_can_create(self):
        self.api.force_authenticate(user=self.su)
        self.assertTrue(self.api.get("/api/v1/tasks/meta/", **H).json()["can_create"])
        self.api.force_authenticate(user=self.dev)
        self.assertFalse(self.api.get("/api/v1/tasks/meta/", **H).json()["can_create"])

    def test_each_task_tells_the_user_what_they_may_do(self):
        self.api.force_authenticate(user=self.su)
        tid = self.api.post("/api/v1/tasks/", {"project": self.project.id, "title": "T", "assignee": self.dev.id},
                            format="json", **H).json()["id"]
        url = f"/api/v1/tasks/{tid}/"
        body = self.api.get(url, **H).json()
        self.assertTrue(body["can_edit"] and body["can_update_status"])
        self.api.force_authenticate(user=self.dev)
        body = self.api.get(url, **H).json()
        self.assertFalse(body["can_edit"])
        self.assertTrue(body["can_update_status"])
        self.api.force_authenticate(user=self.dev2)
        body = self.api.get(url, **H).json()
        self.assertFalse(body["can_edit"] or body["can_update_status"])
