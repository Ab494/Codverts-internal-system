import importlib

from django.test import TestCase

from apps.clients.models import Client
from apps.projects.models import Project
from apps.systems.models import Deployment, Module, System

fold = importlib.import_module("apps.systems.migrations.0003_fold_systems_into_projects").fold_systems_into_projects


class FoldTests(TestCase):
    def setUp(self):
        self.acme = Client.objects.create(name="Acme")

    def run_fold(self):
        return fold(System, Project, Module, Deployment)

    def test_single_project_receives_modules_deployments_and_kind(self):
        system = System.objects.create(name="Watupos", kind="saas")
        project = Project.objects.create(name="Watupos build", client=self.acme, system=system)
        module = Module.objects.create(system=system, name="POS")
        dep = Deployment.objects.create(system=system, client=self.acme)
        self.run_fold()
        project.refresh_from_db(); module.refresh_from_db(); dep.refresh_from_db()
        self.assertEqual(project.kind, "saas")
        self.assertEqual(module.project_id, project.id)
        self.assertEqual(dep.project_id, project.id)

    def test_system_without_project_gets_one_from_its_deployment_client(self):
        system = System.objects.create(name="Orphan", kind="custom", description="d")
        module = Module.objects.create(system=system, name="Reports")
        Deployment.objects.create(system=system, client=self.acme)
        self.run_fold()
        project = Project.objects.get(system=system)
        self.assertEqual(project.client_id, self.acme.id)
        self.assertEqual(project.description, "d")
        module.refresh_from_db()
        self.assertEqual(module.project_id, project.id)

    def test_system_without_project_or_client_is_skipped_and_reported(self):
        system = System.objects.create(name="Nothing")
        module = Module.objects.create(system=system, name="POS")
        report = self.run_fold()
        self.assertEqual(Project.objects.count(), 0)
        module.refresh_from_db()
        self.assertIsNone(module.project_id)
        self.assertTrue(any("SKIPPED" in line and "Nothing" in line for line in report))

    def test_extra_projects_are_based_on_the_earliest(self):
        system = System.objects.create(name="Safgo")
        first = Project.objects.create(name="Safgo build", client=self.acme, system=system)
        second = Project.objects.create(name="Safgo reports", client=self.acme, system=system)
        module = Module.objects.create(system=system, name="POS")
        self.run_fold()
        second.refresh_from_db(); module.refresh_from_db()
        self.assertEqual(second.based_on_id, first.id)
        self.assertEqual(module.project_id, first.id)

    def test_running_twice_changes_nothing_more(self):
        system = System.objects.create(name="Safgo")
        Project.objects.create(name="Safgo build", client=self.acme, system=system)
        Module.objects.create(system=system, name="POS")
        self.run_fold()
        count = Project.objects.count()
        second_report = self.run_fold()
        self.assertEqual(Project.objects.count(), count)
        self.assertEqual(second_report, [])
