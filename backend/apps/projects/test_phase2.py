from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.clients.models import Client
from apps.organization.models import Skill

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}


class ProjectRequirementsAndTechnologiesTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(user=User.objects.create_superuser(email="root@test.local", password="x"))
        self.client_obj = Client.objects.create(name="Acme")
        self.django = Skill.objects.create(name="Django")
        self.next = Skill.objects.create(name="Next.js")

    def test_create_with_requirements_and_technologies(self):
        r = self.api.post("/api/v1/projects/", {
            "name": "Portal", "client": self.client_obj.id,
            "requirements": "Login, invoices, reports.",
            "technologies": [self.django.id, self.next.id],
        }, format="json", **H)
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual(body["requirements"], "Login, invoices, reports.")
        self.assertEqual(sorted(body["technology_names"]), ["Django", "Next.js"])

    def test_technologies_can_be_changed(self):
        pid = self.api.post("/api/v1/projects/", {"name": "P", "client": self.client_obj.id,
                            "technologies": [self.django.id]}, format="json", **H).json()["id"]
        r = self.api.patch(f"/api/v1/projects/{pid}/", {"technologies": [self.next.id]}, format="json", **H)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["technology_names"], ["Next.js"])
