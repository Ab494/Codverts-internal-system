from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.clients.models import Client

from .models import Project, ProjectAccess, ProjectHandover, ProjectTechnicalRecord

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
HAND_OVER = "/api/v1/project-access/hand-over/"
HANDOVER = "/api/v1/project-handovers/"
TECH = "/api/v1/project-technical/"


class TechnicalHandoverTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="Safgo", client=Client.objects.create(name="Safgo Ltd"))
        self.sender = User.objects.create_superuser(email="steve@test.local", password="x")
        self.receiver = User.objects.create_user(email="evans@test.local", password="x")
        self.record = ProjectTechnicalRecord.objects.create(
            project=self.project, domain_name="safgo.example", server_ip="10.0.0.5",
            database="Postgres 16", hosting_provider="Contabo",
        )
        self.as_(self.sender)
        r = self.api.post(
            HANDOVER,
            {"project": self.project.id, "access_received": True, "received_by": self.receiver.id},
            format="json", **H,
        )
        self.assertEqual(r.status_code, 201, r.content)
        self.handover_id = r.json()["id"]

    def as_(self, user):
        self.api.force_authenticate(user=user)

    def hand_over(self, technical, ids=None):
        self.as_(self.sender)
        return self.api.post(
            HAND_OVER, {"project": self.project.id, "ids": ids or [], "technical": technical}, format="json", **H
        )

    def send(self):
        self.as_(self.sender)
        r = self.api.post(f"{HANDOVER}{self.handover_id}/submit/", {}, format="json", **H)
        self.assertEqual(r.status_code, 200, r.content)

    def view_as(self, user):
        self.as_(user)
        r = self.api.get(f"{TECH}?project={self.project.id}", **H)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()["results"][0]

    def test_ticked_fields_are_stored(self):
        r = self.hand_over(["domain_name", "database"])
        self.assertEqual(r.status_code, 200, r.content)
        self.record.refresh_from_db()
        self.assertEqual(sorted(self.record.handed_over_fields), ["database", "domain_name"])

    def test_receiver_only_sees_ticked_fields(self):
        self.hand_over(["domain_name", "database"])
        self.send()
        data = self.view_as(self.receiver)
        self.assertEqual(data["domain_name"], "safgo.example")
        self.assertEqual(data["database"], "Postgres 16")
        self.assertEqual(data["hosting_provider"], "")
        self.assertIsNone(data["server_ip"])

    def test_unticking_revokes_before_acceptance(self):
        self.hand_over(["domain_name", "database"])
        self.hand_over(["domain_name"])
        self.send()
        data = self.view_as(self.receiver)
        self.assertEqual(data["database"], "")
        self.assertEqual(data["domain_name"], "safgo.example")

    def test_the_sender_still_sees_everything(self):
        self.hand_over(["domain_name"])
        data = self.view_as(self.sender)
        self.assertEqual(data["server_ip"], "10.0.0.5")
        self.assertEqual(data["hosting_provider"], "Contabo")

    def test_empty_or_unknown_fields_are_rejected_and_nothing_changes(self):
        access = ProjectAccess.objects.create(project=self.project, label="SSH")
        r = self.hand_over(["staging_url"], ids=[access.id])
        self.assertEqual(r.status_code, 400)
        access.refresh_from_db()
        self.assertFalse(access.in_handover)
        self.assertEqual(self.hand_over(["not_a_field"]).status_code, 400)
        self.record.refresh_from_db()
        self.assertEqual(self.record.handed_over_fields, [])

    def test_ticking_nothing_is_rejected(self):
        self.assertEqual(self.hand_over([]).status_code, 400)

    def test_after_acceptance_ticks_only_add(self):
        self.hand_over(["domain_name"])
        ProjectHandover.objects.filter(pk=self.handover_id).update(status="accepted")
        r = self.hand_over(["database"])
        self.assertEqual(r.status_code, 200, r.content)
        self.record.refresh_from_db()
        self.assertEqual(sorted(self.record.handed_over_fields), ["database", "domain_name"])
