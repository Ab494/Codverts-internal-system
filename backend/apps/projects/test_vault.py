import os
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.clients.models import Client

from .models import Project, ProjectAccess, ProjectSecretLog

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
URL = "/api/v1/project-access/"
KEY = Fernet.generate_key().decode()


@override_settings(SECRETS_ENCRYPTION_KEY=KEY)
class VaultTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="Safgo", client=Client.objects.create(name="Safgo Ltd"))
        self.su = User.objects.create_superuser(email="root@test.local", password="x")
        self.api.force_authenticate(user=self.su)

    def create(self, **extra):
        data = {"project": self.project.id, "label": "CyberPanel", "username": "evans", **extra}
        return self.api.post(URL, data, format="json", **H)

    def test_password_is_encrypted_and_never_returned(self):
        r = self.create(password="s3cret-pass")
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertTrue(body["has_secret"])
        self.assertNotIn("password", body)
        self.assertNotIn("s3cret-pass", r.content.decode())
        stored = ProjectAccess.objects.get(pk=body["id"]).secret_encrypted
        self.assertTrue(stored)
        self.assertNotIn("s3cret-pass", stored)
        listing = self.api.get(URL, **H).content.decode()
        self.assertNotIn("s3cret-pass", listing)
        self.assertNotIn(stored, listing)

    def test_reveal_returns_password_and_both_actions_are_logged(self):
        pk = self.create(password="s3cret-pass").json()["id"]
        r = self.api.post(f"{URL}{pk}/reveal/", **H)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["password"], "s3cret-pass")
        actions = set(ProjectSecretLog.objects.filter(access_id=pk).values_list("action", flat=True))
        self.assertEqual(actions, {"set", "revealed"})

    def test_editing_keeps_password_and_clear_removes_it(self):
        pk = self.create(password="abc").json()["id"]
        r = self.api.patch(f"{URL}{pk}/", {"label": "Panel"}, format="json", **H)
        self.assertTrue(r.json()["has_secret"])
        r = self.api.patch(f"{URL}{pk}/", {"clear_password": True}, format="json", **H)
        self.assertFalse(r.json()["has_secret"])
        self.assertEqual(self.api.post(f"{URL}{pk}/reveal/", **H).status_code, 400)

    def test_user_without_technical_access_cannot_reveal(self):
        pk = self.create(password="abc").json()["id"]
        plain = User.objects.create_user(email="plain@test.local", password="x")
        self.api.force_authenticate(user=plain)
        self.assertEqual(self.api.post(f"{URL}{pk}/reveal/", **H).status_code, 403)

    @override_settings(SECRETS_ENCRYPTION_KEY="")
    def test_without_a_key_saving_a_password_is_refused(self):
        with patch.dict(os.environ, {"SECRETS_ENCRYPTION_KEY": ""}):
            r = self.create(password="abc")
        self.assertEqual(r.status_code, 503)
        self.assertFalse(ProjectAccess.objects.exists())
