from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.accounts.models import Role
from apps.clients.models import Client
from apps.projects.models import Phase, Project, Task
from apps.systems.models import Module, System

User = get_user_model()


def make_user(email, role_slug):
    user = User.objects.create_user(email=email, password="Passw0rd!x", first_name="T", last_name="User")
    role, _ = Role.objects.get_or_create(slug=role_slug, defaults={"name": role_slug})
    user.roles.add(role)
    return user


class PhaseApiTests(APITestCase):
    def setUp(self):
        self.pm = make_user("pm@example.com", "project-manager")
        self.fin = make_user("fin@example.com", "finance")
        client = Client.objects.create(name="Acme")
        self.p1 = Project.objects.create(name="P1", client=client)
        self.p2 = Project.objects.create(name="P2", client=client)
        self.client.force_authenticate(self.pm)

    def test_payment_percentages_cannot_pass_100(self):
        post = lambda pct: self.client.post(
            "/api/v1/phases/", {"project": self.p1.id, "name": "x", "payment_percent": pct}, format="json"
        )
        self.assertEqual(post("60").status_code, 201)
        self.assertEqual(post("50").status_code, 400)
        self.assertEqual(post("40").status_code, 201)

    def test_end_date_before_start_is_rejected(self):
        res = self.client.post(
            "/api/v1/phases/",
            {"project": self.p1.id, "name": "x", "start_date": "2026-10-10", "end_date": "2026-10-01"},
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    def test_phase_with_tasks_cannot_be_deleted(self):
        phase = Phase.objects.create(project=self.p1, name="Build")
        Task.objects.create(project=self.p1, title="t", phase=phase)
        self.assertEqual(self.client.delete(f"/api/v1/phases/{phase.id}/").status_code, 400)
        empty = Phase.objects.create(project=self.p1, name="Empty")
        self.assertEqual(self.client.delete(f"/api/v1/phases/{empty.id}/").status_code, 204)

    def test_finance_reads_phases_without_task_counts(self):
        Phase.objects.create(project=self.p1, name="Build")
        self.client.force_authenticate(self.fin)
        res = self.client.get("/api/v1/phases/")
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.data["results"][0]["task_total"])
        self.assertEqual(
            self.client.post("/api/v1/phases/", {"project": self.p1.id, "name": "x"}, format="json").status_code, 403
        )


class TaskLinkTests(APITestCase):
    def setUp(self):
        self.pm = make_user("pm@example.com", "project-manager")
        client = Client.objects.create(name="Acme")
        self.p1 = Project.objects.create(name="P1", client=client)
        self.p2 = Project.objects.create(name="P2", client=client)
        self.system = System.objects.create(name="Watupos")
        self.other = System.objects.create(name="Sysco")
        self.mod = Module.objects.create(system=self.system, name="POS")
        self.other_mod = Module.objects.create(system=self.other, name="SMS")
        self.client.force_authenticate(self.pm)

    def post_task(self, **extra):
        return self.client.post(
            "/api/v1/tasks/", {"project": self.p1.id, "title": "t", **extra}, format="json"
        )

    def test_module_needs_a_system_on_the_project(self):
        self.assertEqual(self.post_task(module=self.mod.id).status_code, 400)

    def test_module_must_belong_to_the_projects_system(self):
        res = self.client.patch(f"/api/v1/projects/{self.p1.id}/", {"system": self.system.id}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["system_name"], "Watupos")
        self.assertEqual(self.post_task(module=self.other_mod.id).status_code, 400)
        ok = self.post_task(module=self.mod.id)
        self.assertEqual(ok.status_code, 201)
        self.assertEqual(ok.data["module_name"], "POS")

    def test_phase_must_belong_to_the_tasks_project(self):
        other_phase = Phase.objects.create(project=self.p2, name="Other")
        self.assertEqual(self.post_task(phase=other_phase.id).status_code, 400)
        mine = Phase.objects.create(project=self.p1, name="Build")
        self.assertEqual(self.post_task(phase=mine.id).status_code, 201)
