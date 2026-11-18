from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role, RolePermission
from apps.clients.models import Client

from .models import Project, ProjectAccess

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
ACCESS = "/api/v1/project-access/"
HAND_OVER = "/api/v1/project-access/hand-over/"
HANDOVER = "/api/v1/project-handovers/"
TECH = "/api/v1/project-technical/"


def user_with(codes, email):
    role = Role.objects.create(name=f"Role {email}")
    for code in codes:
        RolePermission.objects.create(role=role, code=code)
    user = User.objects.create_user(email=email, password="x")
    user.roles.add(role)
    return user


class SpecificCodeTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="Safgo", client=Client.objects.create(name="Safgo Ltd"))
        self.row = ProjectAccess.objects.create(project=self.project, label="Panel")

    def call(self, user, method, url, data=None):
        self.api.force_authenticate(user=user)
        return getattr(self.api, method)(url, data or {}, format="json", **H)

    def test_add_access_alone_adds_but_cannot_edit_or_delete(self):
        u = user_with(["technical.add_access"], "add@test.local")
        self.assertEqual(self.call(u, "post", ACCESS, {"project": self.project.id, "label": "New"}).status_code, 201)
        self.assertEqual(self.call(u, "patch", f"{ACCESS}{self.row.id}/", {"label": "X"}).status_code, 403)
        self.assertEqual(self.call(u, "delete", f"{ACCESS}{self.row.id}/").status_code, 403)

    def test_edit_access_alone_edits_only(self):
        u = user_with(["technical.edit_access"], "edit@test.local")
        self.assertEqual(self.call(u, "patch", f"{ACCESS}{self.row.id}/", {"label": "X"}).status_code, 200)
        self.assertEqual(self.call(u, "post", ACCESS, {"project": self.project.id, "label": "N"}).status_code, 403)
        self.assertEqual(self.call(u, "delete", f"{ACCESS}{self.row.id}/").status_code, 403)

    def test_delete_access_alone_deletes_only(self):
        u = user_with(["technical.delete_access"], "del@test.local")
        self.assertEqual(self.call(u, "patch", f"{ACCESS}{self.row.id}/", {"label": "X"}).status_code, 403)
        self.assertEqual(self.call(u, "delete", f"{ACCESS}{self.row.id}/").status_code, 204)

    def test_edit_record_alone_creates_the_technical_record(self):
        u = user_with(["technical.edit_record"], "rec@test.local")
        self.assertEqual(self.call(u, "post", TECH, {"project": self.project.id}).status_code, 201)
        other = user_with(["technical.edit_access"], "oth@test.local")
        self.assertEqual(self.call(other, "post", TECH, {"project": self.project.id}).status_code, 403)

    def test_hand_over_needs_its_own_code(self):
        body = {"project": self.project.id, "ids": [self.row.id]}
        a = user_with(["technical.edit_access"], "a@test.local")
        b = user_with(["technical.hand_over_access"], "b@test.local")
        self.assertEqual(self.call(a, "post", HAND_OVER, body).status_code, 403)
        self.assertEqual(self.call(b, "post", HAND_OVER, body).status_code, 200)

    def test_handover_record_needs_start_code(self):
        a = user_with(["technical.access"], "ha@test.local")
        b = user_with(["handover.start"], "hb@test.local")
        body = {"project": self.project.id}
        self.assertEqual(self.call(a, "post", HANDOVER, body).status_code, 403)
        self.assertEqual(self.call(b, "post", HANDOVER, body).status_code, 201)

    def test_unmigrated_views_still_use_the_old_derived_check(self):
        u = user_with(["tasks.add_task"], "t@test.local")
        self.assertEqual(self.call(u, "get", "/api/v1/tasks/").status_code, 403)
