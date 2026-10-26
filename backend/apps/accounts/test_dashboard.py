from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

User = get_user_model()
URL = "/api/v1/dashboard/summary/"
ADMIN_ONLY = {"users", "recent_activity"}


class DashboardSummaryTests(TestCase):
    def setUp(self):
        self.client_api = APIClient()

    def test_requires_authentication(self):
        r = self.client_api.get(URL, HTTP_HOST="127.0.0.1")
        self.assertIn(r.status_code, (401, 403))

    def test_superuser_gets_every_section(self):
        su = User.objects.create_superuser(email="root@test.local", password="x")
        self.client_api.force_authenticate(user=su)
        r = self.client_api.get(URL, HTTP_HOST="127.0.0.1")
        self.assertEqual(r.status_code, 200)
        for key in ("clients", "sales", "projects", "finance", "team", "users", "recent_activity"):
            self.assertIn(key, r.json())

    def test_plain_user_never_gets_admin_sections(self):
        u = User.objects.create_user(email="plain@test.local", password="x")
        self.client_api.force_authenticate(user=u)
        r = self.client_api.get(URL, HTTP_HOST="127.0.0.1")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(ADMIN_ONLY.isdisjoint(r.json().keys()))

    def test_finance_shape_for_superuser(self):
        su = User.objects.create_superuser(email="root2@test.local", password="x")
        self.client_api.force_authenticate(user=su)
        fin = self.client_api.get(URL, HTTP_HOST="127.0.0.1").json()["finance"]
        self.assertEqual(len(fin["revenue_by_month"]), 6)
        self.assertEqual(fin["outstanding_count"], 0)
        self.assertEqual(fin["outstanding_balance"], "0")
