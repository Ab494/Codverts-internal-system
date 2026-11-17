from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.clients.models import Client

from .models import Project

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
PROJECTS = "/api/v1/projects/"
HANDOVER = "/api/v1/project-handovers/"


class ReceiverCanReadTheirSystemTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        c = Client.objects.create(name="Safgo Ltd")
        self.mine = Project.objects.create(name="Safgo", client=c)
        self.other_project = Project.objects.create(name="Other", client=c)
        self.sender = User.objects.create_superuser(email="steve@test.local", password="x")
        self.receiver = User.objects.create_user(email="evans@test.local", password="x")
        self.stranger = User.objects.create_user(email="x@test.local", password="x")
        self.api.force_authenticate(user=self.sender)
        r = self.api.post(HANDOVER, {"project": self.mine.id, "received_by": self.receiver.id}, format="json", **H)
        self.hid = r.json()["id"]

    def send(self):
        self.api.force_authenticate(user=self.sender)
        r = self.api.post(f"{HANDOVER}{self.hid}/submit/", {}, format="json", **H)
        self.assertEqual(r.status_code, 200, r.content)

    def test_not_visible_before_the_handover_is_sent(self):
        self.api.force_authenticate(user=self.receiver)
        self.assertEqual(self.api.get(f"{PROJECTS}{self.mine.id}/", **H).status_code, 403)

    def test_receiver_reads_only_their_system(self):
        self.send()
        self.api.force_authenticate(user=self.receiver)
        self.assertEqual(self.api.get(f"{PROJECTS}{self.mine.id}/", **H).status_code, 200)
        self.assertEqual(self.api.get(f"{PROJECTS}{self.other_project.id}/", **H).status_code, 404)
        r = self.api.get(PROJECTS, **H)
        self.assertEqual({p["id"] for p in r.json()["results"]}, {self.mine.id})

    def test_receiver_cannot_write_or_see_summary(self):
        self.send()
        self.api.force_authenticate(user=self.receiver)
        r = self.api.patch(f"{PROJECTS}{self.mine.id}/", {"name": "Hacked"}, format="json", **H)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.api.get(f"{PROJECTS}summary/", **H).status_code, 403)

    def test_stranger_gets_nothing(self):
        self.send()
        self.api.force_authenticate(user=self.stranger)
        self.assertEqual(self.api.get(f"{PROJECTS}{self.mine.id}/", **H).status_code, 403)
