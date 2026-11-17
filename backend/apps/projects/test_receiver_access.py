from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.clients.models import Client

from .models import Project, ProjectAccess, ProjectSecretLog, ProjectTechnicalRecord

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
ACCESS = "/api/v1/project-access/"
HAND_OVER = "/api/v1/project-access/hand-over/"
HANDOVER = "/api/v1/project-handovers/"
TECH = "/api/v1/project-technical/"


class ReceiverSeesWhatIsTickedTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="Safgo", client=Client.objects.create(name="Safgo Ltd"))
        self.sender = User.objects.create_superuser(email="steve@test.local", password="x")
        self.receiver = User.objects.create_user(email="evans@test.local", password="x")
        self.other = User.objects.create_user(email="other@test.local", password="x")
        ProjectTechnicalRecord.objects.create(project=self.project, domain_name="safgo.co.ke")
        self.as_(self.sender)
        self.a = self.make_access("CyberPanel", "pw-a")
        self.b = self.make_access("SSH", "pw-b")
        self.c = self.make_access("Mail", "pw-c")

    def as_(self, user):
        self.api.force_authenticate(user=user)

    def post(self, url, data=None):
        return self.api.post(url, data or {}, format="json", **H)

    def get(self, url):
        return self.api.get(url, **H)

    def make_access(self, label, password):
        r = self.post(ACCESS, {"project": self.project.id, "label": label, "password": password})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["id"]

    def new_handover(self, **extra):
        r = self.post(HANDOVER, {"project": self.project.id, "received_by": self.receiver.id, **extra})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["id"]

    def tick(self, ids):
        r = self.post(HAND_OVER, {"project": self.project.id, "ids": ids})
        self.assertEqual(r.status_code, 200, r.content)

    def send(self, hid):
        r = self.post(f"{HANDOVER}{hid}/submit/")
        self.assertEqual(r.status_code, 200, r.content)

    def visible_ids(self, user):
        self.as_(user)
        r = self.get(f"{ACCESS}?project={self.project.id}")
        self.assertEqual(r.status_code, 200, r.content)
        return {row["id"] for row in r.json()["results"]}

    def test_nothing_visible_before_the_handover_is_sent(self):
        hid = self.new_handover()
        self.tick([self.a])
        self.as_(self.receiver)
        self.assertEqual(self.get(f"{ACCESS}?project={self.project.id}").status_code, 403)
        self.assertEqual(self.get(f"{TECH}?project={self.project.id}").status_code, 403)
        self.as_(self.sender)
        self.send(hid)

    def test_receiver_sees_only_ticked_logins_and_all_technical_details(self):
        hid = self.new_handover()
        self.tick([self.a, self.b])
        self.send(hid)
        self.assertEqual(self.visible_ids(self.receiver), {self.a, self.b})
        self.as_(self.receiver)
        r = self.get(f"{TECH}?project={self.project.id}")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["count"], 1)
        r = self.get(f"{HANDOVER}?project={self.project.id}")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["count"], 1)

    def test_unrelated_user_sees_nothing(self):
        hid = self.new_handover()
        self.tick([self.a])
        self.send(hid)
        self.as_(self.other)
        self.assertEqual(self.get(f"{ACCESS}?project={self.project.id}").status_code, 403)
        self.assertEqual(self.get(f"{TECH}?project={self.project.id}").status_code, 403)

    def test_reveal_only_on_ticked_and_it_is_logged(self):
        hid = self.new_handover()
        self.tick([self.a])
        self.send(hid)
        self.as_(self.receiver)
        r = self.post(f"{ACCESS}{self.a}/reveal/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["password"], "pw-a")
        self.assertTrue(ProjectSecretLog.objects.filter(access_id=self.a, user=self.receiver).exists())
        self.assertEqual(self.post(f"{ACCESS}{self.c}/reveal/").status_code, 403)

    def test_receiver_cannot_write(self):
        hid = self.new_handover()
        self.tick([self.a])
        self.send(hid)
        self.as_(self.receiver)
        r = self.post(ACCESS, {"project": self.project.id, "label": "Sneaky"})
        self.assertEqual(r.status_code, 403)
        r = self.api.patch(f"{ACCESS}{self.a}/", {"label": "Renamed"}, format="json", **H)
        self.assertEqual(r.status_code, 403)

    def test_unticking_before_accept_removes_access(self):
        hid = self.new_handover()
        self.tick([self.a, self.b])
        self.send(hid)
        self.as_(self.sender)
        self.tick([self.a])
        self.assertEqual(self.visible_ids(self.receiver), {self.a})
        self.assertEqual(ProjectAccess.objects.get(pk=self.b).handed_over_at, None)

    def test_unticking_after_accept_does_not_remove_access(self):
        hid = self.new_handover()
        self.tick([self.a, self.b])
        self.send(hid)
        self.as_(self.receiver)
        r = self.post(f"{HANDOVER}{hid}/accept/", {"verified": True})
        self.assertEqual(r.status_code, 200, r.content)
        self.as_(self.sender)
        self.tick([self.a])
        self.assertEqual(self.visible_ids(self.receiver), {self.a, self.b})

    def test_accept_needs_something_handed_over(self):
        ProjectAccess.objects.filter(project=self.project).update(in_handover=False)
        hid = self.new_handover()
        self.send(hid)
        self.as_(self.receiver)
        r = self.post(f"{HANDOVER}{hid}/accept/", {"verified": True})
        self.assertEqual(r.status_code, 400, r.content)
        self.assertIn("Nothing was handed over", r.content.decode())

    def test_ticking_sets_access_details_on_a_draft(self):
        hid = self.new_handover(access_received=False)
        self.tick([self.a])
        h = self.get(f"{HANDOVER}{hid}/").json()
        self.assertTrue(h["access_received"])
