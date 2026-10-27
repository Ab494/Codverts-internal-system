from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.clients.models import Client

from .models import Project, ProjectAccess, ProjectMember

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
ACCESS = "/api/v1/project-access/"
HANDOVER = "/api/v1/project-handovers/"


class HandoverWorkflowTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="Safgo", client=Client.objects.create(name="Safgo Ltd"))
        self.sender = User.objects.create_superuser(email="steve@test.local", password="x")
        self.receiver = User.objects.create_user(email="evans@test.local", password="x")
        self.other = User.objects.create_user(email="other@test.local", password="x")

    def as_(self, user):
        self.api.force_authenticate(user=user)

    def post(self, url, data=None):
        return self.api.post(url, data or {}, format="json", **H)

    def new_handover(self, with_receiver=True):
        self.as_(self.sender)
        data = {"project": self.project.id, "access_received": True}
        if with_receiver:
            data["received_by"] = self.receiver.id
        r = self.post(HANDOVER, data)
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def test_sender_is_recorded_and_starts_as_draft(self):
        h = self.new_handover()
        self.assertEqual(h["status"], "draft")
        self.assertEqual(h["from_user"], self.sender.id)

    def test_full_flow_accept(self):
        ProjectAccess.objects.create(project=self.project, label="CyberPanel")
        hid = self.new_handover()["id"]
        r = self.post(f"{HANDOVER}{hid}/submit/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["status"], "handed_over")

        r = self.api.patch(f"{HANDOVER}{hid}/", {"notes": "late edit"}, format="json", **H)
        self.assertEqual(r.status_code, 400)

        self.as_(self.other)
        self.assertEqual(self.post(f"{HANDOVER}{hid}/accept/", {"verified": True}).status_code, 403)

        self.as_(self.receiver)
        self.assertEqual(self.post(f"{HANDOVER}{hid}/accept/").status_code, 400)
        r = self.post(f"{HANDOVER}{hid}/accept/", {"verified": True})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["status"], "accepted")
        self.assertTrue(r.json()["verified_working"])
        self.assertTrue(ProjectMember.objects.filter(project=self.project, user=self.receiver).exists())
        self.assertIsNotNone(ProjectAccess.objects.get(project=self.project).verified_on)

    def test_submit_requires_a_receiver(self):
        hid = self.new_handover(with_receiver=False)["id"]
        self.assertEqual(self.post(f"{HANDOVER}{hid}/submit/").status_code, 400)

    def test_send_back_needs_note_then_can_be_fixed_and_resubmitted(self):
        hid = self.new_handover()["id"]
        self.post(f"{HANDOVER}{hid}/submit/")
        self.as_(self.receiver)
        self.assertEqual(self.post(f"{HANDOVER}{hid}/return/", {"note": "  "}).status_code, 400)
        r = self.post(f"{HANDOVER}{hid}/return/", {"note": "No database dump"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["status"], "returned")
        self.assertEqual(r.json()["return_note"], "No database dump")

        self.as_(self.sender)
        r = self.api.patch(f"{HANDOVER}{hid}/", {"database_received": True}, format="json", **H)
        self.assertEqual(r.status_code, 200, r.content)
        r = self.post(f"{HANDOVER}{hid}/submit/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["return_note"], "")

    def test_one_handover_per_project(self):
        self.new_handover()
        r = self.post(HANDOVER, {"project": self.project.id})
        self.assertEqual(r.status_code, 400)


class AccessRecordTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="Safgo", client=Client.objects.create(name="Safgo Ltd"))
        self.su = User.objects.create_superuser(email="root@test.local", password="x")

    def test_record_access_entry(self):
        self.api.force_authenticate(user=self.su)
        r = self.api.post(ACCESS, {
            "project": self.project.id, "access_type": "hosting_panel", "label": "CyberPanel",
            "url": "https://149.102.129.102:8090/", "username": "evans",
            "credentials_reference": "Bitwarden: Safgo CyberPanel",
            "received_from": "Steve Alila", "received_via": "password_manager",
        }, format="json", **H)
        self.assertEqual(r.status_code, 201, r.content)

    def test_password_in_reference_or_notes_is_rejected(self):
        self.api.force_authenticate(user=self.su)
        base = {"project": self.project.id, "label": "Panel"}
        for extra in ({"credentials_reference": "password: abc"}, {"notes": "Password: masked"}):
            r = self.api.post(ACCESS, {**base, **extra}, format="json", **H)
            self.assertEqual(r.status_code, 400)

    def test_user_without_role_is_denied(self):
        u = User.objects.create_user(email="plain@test.local", password="x")
        self.api.force_authenticate(user=u)
        self.assertEqual(self.api.get(ACCESS, **H).status_code, 403)
        self.assertEqual(self.api.get(HANDOVER, **H).status_code, 403)
