from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.clients.models import Client

from .models import Project

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
URL = "/api/v1/projects/summary/"


class ProjectSummaryTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.client_obj = Client.objects.create(name="Safgo Ltd")
        self.admin = User.objects.create_superuser(email="steve@test.local", password="x")
        self.plain = User.objects.create_user(email="plain@test.local", password="x")
        self.api.force_authenticate(user=self.admin)

    def test_counts_whole_register(self):
        past = timezone.localdate() - timedelta(days=3)
        future = timezone.localdate() + timedelta(days=3)
        Project.objects.create(name="A", client=self.client_obj, status="active", deadline=past)
        Project.objects.create(name="B", client=self.client_obj, status="planning", deadline=future)
        Project.objects.create(name="C", client=self.client_obj, status="completed", deadline=past)
        Project.objects.create(name="D", kind="saas", status="on_hold", deadline=past)
        Project.objects.create(name="E", client=self.client_obj, status="cancelled")
        r = self.api.get(URL, **H)
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        self.assertEqual(d["total"], 5)
        self.assertEqual(d["active"], 1)
        self.assertEqual(d["planning"], 1)
        self.assertEqual(d["on_hold"], 1)
        self.assertEqual(d["completed"], 1)
        self.assertEqual(d["cancelled"], 1)
        self.assertEqual(d["custom"], 4)
        self.assertEqual(d["saas"], 1)
        self.assertEqual(d["overdue"], 2)

    def test_empty_register_is_all_zero(self):
        d = self.api.get(URL, **H).json()
        self.assertTrue(all(v == 0 for v in d.values()), d)

    def test_user_without_projects_access_is_refused(self):
        self.api.force_authenticate(user=self.plain)
        self.assertEqual(self.api.get(URL, **H).status_code, 403)
