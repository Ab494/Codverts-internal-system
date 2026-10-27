from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.clients.models import Client

from .models import Project, Task

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
TASKS = "/api/v1/tasks/"
COMMENTS = "/api/v1/task-comments/"


def rows(response):
    data = response.json()
    return data["results"] if isinstance(data, dict) else data


class TaskTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="POS", client=Client.objects.create(name="Acme"))
        self.su = User.objects.create_superuser(email="root@test.local", password="x")
        role, _ = Role.objects.get_or_create(slug="developer", defaults={"name": "Developer"})
        self.dev = User.objects.create_user(email="dev@test.local", password="x")
        self.dev2 = User.objects.create_user(email="dev2@test.local", password="x")
        self.dev.roles.add(role)
        self.dev2.roles.add(role)

    def as_(self, user):
        self.api.force_authenticate(user=user)

    def make(self, **extra):
        data = {"project": self.project.id, "title": "Fix login", "assignee": self.dev.id, **extra}
        self.as_(self.su)
        r = self.api.post(TASKS, data, format="json", **H)
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def test_create_defaults(self):
        t = self.make()
        self.assertEqual(t["status"], "todo")
        self.assertEqual(t["created_by"], self.su.id)
        self.assertEqual(t["assignee_name"], self.dev.full_name)

    def test_done_sets_progress_and_completed_and_reopen_clears_it(self):
        tid = self.make()["id"]
        r = self.api.patch(f"{TASKS}{tid}/", {"status": "done"}, format="json", **H)
        self.assertEqual(r.json()["progress"], 100)
        self.assertIsNotNone(r.json()["completed_at"])
        r = self.api.patch(f"{TASKS}{tid}/", {"status": "in_progress"}, format="json", **H)
        self.assertIsNone(r.json()["completed_at"])

    def test_assignee_can_update_status_but_not_other_fields(self):
        tid = self.make()["id"]
        self.as_(self.dev)
        r = self.api.patch(f"{TASKS}{tid}/", {"status": "in_progress", "progress": 40}, format="json", **H)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.api.patch(f"{TASKS}{tid}/", {"title": "Hijack"}, format="json", **H).status_code, 403)

    def test_other_developer_cannot_update_and_cannot_create(self):
        tid = self.make()["id"]
        self.as_(self.dev2)
        self.assertEqual(self.api.patch(f"{TASKS}{tid}/", {"status": "done"}, format="json", **H).status_code, 403)
        r = self.api.post(TASKS, {"project": self.project.id, "title": "x"}, format="json", **H)
        self.assertEqual(r.status_code, 403)

    def test_mine_and_overdue_filters(self):
        yesterday = str(timezone.localdate() - timedelta(days=1))
        self.make(title="Mine late", due_date=yesterday)
        done = self.make(title="Mine late but done", due_date=yesterday)
        self.api.patch(f"{TASKS}{done['id']}/", {"status": "done"}, format="json", **H)
        self.make(title="Someone else", assignee=self.dev2.id)
        self.as_(self.dev)
        self.assertEqual(len(rows(self.api.get(f"{TASKS}?mine=true", **H))), 2)
        late = rows(self.api.get(f"{TASKS}?overdue=true", **H))
        self.assertEqual([t["title"] for t in late], ["Mine late"])
        self.assertTrue(late[0]["is_overdue"])

    def test_blocker_blocks_and_solution_unblocks(self):
        tid = self.make()["id"]
        self.as_(self.dev)
        r = self.api.post(COMMENTS, {"task": tid, "kind": "blocker", "body": "Need server access"}, format="json", **H)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(Task.objects.get(pk=tid).status, "blocked")
        self.api.post(COMMENTS, {"task": tid, "kind": "solution", "body": "Access granted"}, format="json", **H)
        self.assertEqual(Task.objects.get(pk=tid).status, "in_progress")

    def test_comments_are_editable_by_their_author_only(self):
        tid = self.make()["id"]
        self.as_(self.dev)
        cid = self.api.post(COMMENTS, {"task": tid, "body": "hello"}, format="json", **H).json()["id"]
        self.as_(self.dev2)
        self.assertEqual(self.api.patch(f"{COMMENTS}{cid}/", {"body": "edited"}, format="json", **H).status_code, 403)
        self.as_(self.dev)
        self.assertEqual(self.api.patch(f"{COMMENTS}{cid}/", {"body": "edited"}, format="json", **H).status_code, 200)

    def test_user_without_role_is_denied(self):
        self.as_(User.objects.create_user(email="plain@test.local", password="x"))
        self.assertEqual(self.api.get(TASKS, **H).status_code, 403)
        self.assertEqual(self.api.get(COMMENTS, **H).status_code, 403)
