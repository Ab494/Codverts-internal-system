from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.clients.models import Client

from .models import Project, ProjectAccess

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
ACCESS = "/api/v1/project-access/"
HAND_OVER = "/api/v1/project-access/hand-over/"
HANDOVER = "/api/v1/project-handovers/"


class AccessHandOverTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        client = Client.objects.create(name="Safgo Ltd")
        self.project = Project.objects.create(name="Safgo", client=client)
        self.other_project = Project.objects.create(name="Other", client=client)
        self.sender = User.objects.create_superuser(email="steve@test.local", password="x")
        self.receiver = User.objects.create_user(email="evans@test.local", password="x")
        self.plain = User.objects.create_user(email="plain@test.local", password="x")
        self.a = ProjectAccess.objects.create(project=self.project, label="CyberPanel")
        self.b = ProjectAccess.objects.create(project=self.project, label="Production SSH")
        self.c = ProjectAccess.objects.create(project=self.project, label="Mail gateway")
        self.foreign = ProjectAccess.objects.create(project=self.other_project, label="Other panel")
        self.api.force_authenticate(user=self.sender)

    def post(self, url, data=None):
        return self.api.post(url, data or {}, format="json", **H)

    def test_stamps_only_ticked_rows(self):
        r = self.post(HAND_OVER, {"project": self.project.id, "ids": [self.a.id, self.b.id], "to": self.receiver.id})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["handed_over"], 2)
        for row in (self.a, self.b):
            row.refresh_from_db()
            self.assertTrue(row.in_handover)
            self.assertIsNotNone(row.handed_over_at)
            self.assertEqual(row.handed_over_to_id, self.receiver.id)
        self.c.refresh_from_db()
        self.assertFalse(self.c.in_handover)
        self.assertIsNone(self.c.handed_over_at)
        self.assertIsNone(self.c.handed_over_to_id)

    def test_defaults_to_the_handover_receiver(self):
        r = self.post(HANDOVER, {"project": self.project.id, "received_by": self.receiver.id})
        self.assertEqual(r.status_code, 201, r.content)
        r = self.post(HAND_OVER, {"project": self.project.id, "ids": [self.a.id]})
        self.assertEqual(r.status_code, 200, r.content)
        self.a.refresh_from_db()
        self.assertEqual(self.a.handed_over_to_id, self.receiver.id)

    def test_rejects_ids_from_another_system_and_writes_nothing(self):
        r = self.post(HAND_OVER, {"project": self.project.id, "ids": [self.a.id, self.foreign.id]})
        self.assertEqual(r.status_code, 400)
        for row in (self.a, self.foreign):
            row.refresh_from_db()
            self.assertFalse(row.in_handover)
            self.assertIsNone(row.handed_over_at)

    def test_requires_at_least_one_tick(self):
        self.assertEqual(self.post(HAND_OVER, {"project": self.project.id, "ids": []}).status_code, 400)
        self.assertEqual(self.post(HAND_OVER, {"project": self.project.id}).status_code, 400)

    def test_unknown_recipient_is_rejected(self):
        r = self.post(HAND_OVER, {"project": self.project.id, "ids": [self.a.id], "to": 999999})
        self.assertEqual(r.status_code, 400)
        self.a.refresh_from_db()
        self.assertFalse(self.a.in_handover)

    def test_user_without_technical_access_is_refused(self):
        self.api.force_authenticate(user=self.plain)
        r = self.post(HAND_OVER, {"project": self.project.id, "ids": [self.a.id]})
        self.assertEqual(r.status_code, 403)
        self.a.refresh_from_db()
        self.assertFalse(self.a.in_handover)

    def test_tick_can_be_saved_but_stamps_cannot_be_forged(self):
        r = self.api.patch(
            f"{ACCESS}{self.a.id}/",
            {"in_handover": True, "handed_over_to": self.receiver.id},
            format="json", **H,
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["in_handover"])
        self.assertIsNone(r.json()["handed_over_to"])
        self.assertIsNone(r.json()["handed_over_at"])
        self.assertNotIn("password", r.json())
