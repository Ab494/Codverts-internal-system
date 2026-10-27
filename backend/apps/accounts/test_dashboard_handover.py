from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.clients.models import Client
from apps.projects.models import Project, ProjectHandover

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}


class DashboardHandoverTests(TestCase):
    def test_waiting_count_only_counts_my_sent_handovers(self):
        me = User.objects.create_superuser(email="me@test.local", password="x")
        steve = User.objects.create_user(email="steve@test.local", password="x")
        client = Client.objects.create(name="Acme")
        for i, (receiver, status) in enumerate([(me, "handed_over"), (me, "draft"), (steve, "handed_over")]):
            ProjectHandover.objects.create(
                project=Project.objects.create(name=f"P{i}", client=client),
                from_user=steve, received_by=receiver, status=status,
            )
        api = APIClient()
        api.force_authenticate(user=me)
        r = api.get("/api/v1/dashboard/summary/", **H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["handovers"]["waiting_for_me"], 1)

    def test_user_without_technical_access_has_no_handover_section(self):
        u = User.objects.create_user(email="plain@test.local", password="x")
        api = APIClient()
        api.force_authenticate(user=u)
        self.assertNotIn("handovers", api.get("/api/v1/dashboard/summary/", **H).json())
