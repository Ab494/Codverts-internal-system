from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.clients.models import Client

from .models import Project

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
ACCESS = "/api/v1/project-access/"
HANDOVER = "/api/v1/project-handovers/"


class HandoverTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="Safgo", client=Client.objects.create(name="Safgo Ltd"))
        self.su = User.objects.create_superuser(email="root@test.local", password="x")

    def login_admin(self):
        self.api.force_authenticate(user=self.su)

    def test_record_access_from_handover_email(self):
        self.login_admin()
        r = self.api.post(ACCESS, {
            "project": self.project.id, "access_type": "hosting_panel", "label": "CyberPanel",
            "url": "https://149.102.129.102:8090/", "username": "evans",
            "credentials_reference": "Bitwarden: Safgo CyberPanel",
            "received_from": "Steve Alila", "received_on": "2026-09-16", "received_via": "email",
        }, format="json", **H)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["updated_by"], self.su.id)

    def test_password_in_reference_or_notes_is_rejected(self):
        self.login_admin()
        base = {"project": self.project.id, "label": "Panel"}
        self.assertEqual(self.api.post(ACCESS, {**base, "credentials_reference": "password: abc"}, format="json", **H).status_code, 400)
        self.assertEqual(self.api.post(ACCESS, {**base, "notes": "Password: masked"}, format="json", **H).status_code, 400)

    def test_one_handover_per_project_with_checklist(self):
        self.login_admin()
        data = {"project": self.project.id, "handed_over_by": "Steve Alila", "access_received": True}
        r = self.api.post(HANDOVER, data, format="json", **H)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.json()["access_received"])
        self.assertFalse(r.json()["source_code_received"])
        self.assertEqual(self.api.post(HANDOVER, data, format="json", **H).status_code, 400)

    def test_user_without_role_is_denied(self):
        u = User.objects.create_user(email="plain@test.local", password="x")
        self.api.force_authenticate(user=u)
        self.assertEqual(self.api.get(ACCESS, **H).status_code, 403)
        self.assertEqual(self.api.get(HANDOVER, **H).status_code, 403)
