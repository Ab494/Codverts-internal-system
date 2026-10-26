from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.clients.models import Client

from .models import Project

User = get_user_model()
URL = "/api/v1/project-technical/"
H = {"HTTP_HOST": "127.0.0.1"}


class TechnicalRecordTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="Mobitec", client=Client.objects.create(name="Acme"))
        self.su = User.objects.create_superuser(email="root@test.local", password="x")

    def payload(self, **extra):
        data = {"project": self.project.id, "domain_name": "mobitec.example", "server_ip": "10.0.0.5",
                "hosting_panel": "CyberPanel", "deployment_method": "rsync"}
        data.update(extra)
        return data

    def test_superuser_can_create_and_reads_back(self):
        self.api.force_authenticate(user=self.su)
        r = self.api.post(URL, self.payload(credentials_reference="Bitwarden: Mobitec server"), format="json", **H)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["updated_by"], self.su.id)
        r = self.api.get(f"{URL}?project={self.project.id}", **H)
        self.assertEqual(r.status_code, 200)

    def test_rejects_credentials_that_look_like_secrets(self):
        self.api.force_authenticate(user=self.su)
        r = self.api.post(URL, self.payload(credentials_reference="password: hunter2"), format="json", **H)
        self.assertEqual(r.status_code, 400)

    def test_one_record_per_project(self):
        self.api.force_authenticate(user=self.su)
        self.assertEqual(self.api.post(URL, self.payload(), format="json", **H).status_code, 201)
        self.assertEqual(self.api.post(URL, self.payload(), format="json", **H).status_code, 400)

    def test_user_without_role_is_denied(self):
        u = User.objects.create_user(email="plain@test.local", password="x")
        self.api.force_authenticate(user=u)
        self.assertEqual(self.api.get(URL, **H).status_code, 403)

    def test_sales_role_cannot_read(self):
        role, _ = Role.objects.get_or_create(name="Sales")
        u = User.objects.create_user(email="sales2@test.local", password="x")
        u.roles.add(role)
        self.api.force_authenticate(user=u)
        self.assertEqual(self.api.get(URL, **H).status_code, 403)
