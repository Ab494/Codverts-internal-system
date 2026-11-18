from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role, RolePermission
from apps.clients.models import Client

from .models import Project, ProjectMember

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
ACCESS = "/api/v1/project-access/"
HAND_OVER = "/api/v1/project-access/hand-over/"
HANDOVER = "/api/v1/project-handovers/"
TECH = "/api/v1/project-technical/"
ME = "/api/v1/auth/me/"


def user_with(codes, email):
    role = Role.objects.create(name=f"Role {email}")
    for code in codes:
        RolePermission.objects.create(role=role, code=code)
    user = User.objects.create_user(email=email, password="x")
    user.roles.add(role)
    return user


class PermissionSpotTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="Safgo", client=Client.objects.create(name="Safgo Ltd"))
        self.admin = User.objects.create_superuser(email="root@test.local", password="x")
        self.api.force_authenticate(user=self.admin)
        r = self.api.post(ACCESS, {"project": self.project.id, "label": "Panel", "password": "pw"}, format="json", **H)
        self.access = r.json()["id"]

    def post(self, user, url, data=None):
        self.api.force_authenticate(user=user)
        return self.api.post(url, data or {}, format="json", **H)

    def test_reveal_needs_the_reveal_code(self):
        revealer = user_with(["technical.access", "technical.reveal_passwords"], "rev@test.local")
        viewer = user_with(["technical.access"], "view@test.local")
        self.assertEqual(self.post(revealer, f"{ACCESS}{self.access}/reveal/").status_code, 200)
        self.assertEqual(self.post(viewer, f"{ACCESS}{self.access}/reveal/").status_code, 403)

    def test_project_member_can_still_reveal(self):
        member = user_with(["technical.access"], "mem@test.local")
        ProjectMember.objects.create(project=self.project, user=member, role=ProjectMember.Role.DEVELOPER)
        self.assertEqual(self.post(member, f"{ACCESS}{self.access}/reveal/").status_code, 200)

    def test_hand_over_needs_the_handover_code(self):
        editor = user_with(["technical.access", "technical.edit_access"], "ed@test.local")
        sender = user_with(["technical.access", "technical.edit_access", "technical.hand_over_access"], "send@test.local")
        body = {"project": self.project.id, "ids": [self.access]}
        self.assertEqual(self.post(editor, HAND_OVER, body).status_code, 403)
        self.assertEqual(self.post(sender, HAND_OVER, body).status_code, 200)

    def test_waiting_receiver_is_read_only_until_accept(self):
        receiver = User.objects.create_user(email="evans@test.local", password="x")
        receiver.roles.add(Role.objects.get(slug="technicaldevops"))
        r = self.post(self.admin, HANDOVER, {"project": self.project.id, "received_by": receiver.id})
        hid = r.json()["id"]
        self.post(self.admin, HAND_OVER, {"project": self.project.id, "ids": [self.access]})
        self.assertEqual(self.post(self.admin, f"{HANDOVER}{hid}/submit/").status_code, 200)

        self.api.force_authenticate(user=receiver)
        self.assertEqual(self.api.get(f"{ACCESS}?project={self.project.id}", **H).status_code, 200)
        self.assertEqual(self.post(receiver, ACCESS, {"project": self.project.id, "label": "New"}).status_code, 403)
        self.assertEqual(
            self.api.patch(f"{ACCESS}{self.access}/", {"label": "X"}, format="json", **H).status_code, 403
        )
        self.assertEqual(self.api.delete(f"{ACCESS}{self.access}/", **H).status_code, 403)
        self.assertEqual(self.post(receiver, TECH, {"project": self.project.id}).status_code, 403)
        self.assertEqual(
            self.post(receiver, HAND_OVER, {"project": self.project.id, "ids": [self.access]}).status_code, 403
        )

        self.assertEqual(self.post(receiver, f"{HANDOVER}{hid}/accept/", {"verified": True}).status_code, 200)
        self.assertEqual(self.post(receiver, ACCESS, {"project": self.project.id, "label": "New"}).status_code, 201)

    def test_sender_is_not_blocked(self):
        receiver = User.objects.create_user(email="r@test.local", password="x")
        r = self.post(self.admin, HANDOVER, {"project": self.project.id, "received_by": receiver.id})
        self.post(self.admin, HAND_OVER, {"project": self.project.id, "ids": [self.access]})
        self.post(self.admin, f"{HANDOVER}{r.json()['id']}/submit/")
        self.assertEqual(self.post(self.admin, ACCESS, {"project": self.project.id, "label": "More"}).status_code, 201)

    def test_me_returns_permissions(self):
        user = user_with(["tasks.view", "technical.reveal"], "me@test.local")
        self.api.force_authenticate(user=user)
        r = self.api.get(ME, **H)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["permissions"], ["tasks.view", "technical.reveal"])
