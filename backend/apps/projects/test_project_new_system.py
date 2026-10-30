from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.accounts.models import Role
from apps.clients.models import Client
from apps.projects.models import Project
from apps.systems.models import System

User = get_user_model()


def make_user(email, role_slug):
    user = User.objects.create_user(email=email, password="Passw0rd!x", first_name="T", last_name="User")
    role, _ = Role.objects.get_or_create(slug=role_slug, defaults={"name": role_slug})
    user.roles.add(role)
    return user


class ProjectNewSystemTests(APITestCase):
    def setUp(self):
        self.pm = make_user("pm@example.com", "project-manager")
        self.acme = Client.objects.create(name="Acme")
        self.client.force_authenticate(self.pm)

    def post(self, **extra):
        return self.client.post(
            "/api/v1/projects/", {"client": self.acme.id, "name": "Build", **extra}, format="json"
        )

    def test_new_system_is_created_with_the_project(self):
        res = self.post(new_system_name="Safgo", new_system_kind="saas")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["system_name"], "Safgo")
        system = System.objects.get(name="Safgo")
        self.assertEqual(system.kind, "saas")
        self.assertEqual(Project.objects.get().system_id, system.id)

    def test_existing_system_can_be_picked(self):
        system = System.objects.create(name="Watupos")
        res = self.post(system=system.id)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(System.objects.count(), 1)

    def test_duplicate_name_is_rejected_without_creating_anything(self):
        System.objects.create(name="Watupos")
        res = self.post(new_system_name="watupos")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(System.objects.count(), 1)
        self.assertEqual(Project.objects.count(), 0)

    def test_cannot_pick_and_create_at_once(self):
        system = System.objects.create(name="Watupos")
        res = self.post(system=system.id, new_system_name="Other")
        self.assertEqual(res.status_code, 400)
        self.assertFalse(System.objects.filter(name="Other").exists())

    def test_failed_project_leaves_no_orphan_system(self):
        res = self.client.post(
            "/api/v1/projects/", {"name": "No client", "new_system_name": "Orphan"}, format="json"
        )
        self.assertEqual(res.status_code, 400)
        self.assertFalse(System.objects.filter(name="Orphan").exists())

    def test_existing_project_can_get_a_new_system_on_edit(self):
        project = Project.objects.create(name="Old", client=self.acme)
        res = self.client.patch(
            f"/api/v1/projects/{project.id}/", {"new_system_name": "Added later"}, format="json"
        )
        self.assertEqual(res.status_code, 200)
        project.refresh_from_db()
        self.assertEqual(project.system.name, "Added later")
