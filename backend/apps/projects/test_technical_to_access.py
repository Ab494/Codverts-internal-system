import importlib

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.clients.models import Client

from .models import Project, ProjectAccess, ProjectTechnicalRecord

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
ACCESS = "/api/v1/project-access/"
MIG = importlib.import_module("apps.projects.migrations.0013_technical_to_access")


class AccessHostAndTypesTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.project = Project.objects.create(name="Safgo", client=Client.objects.create(name="Safgo Ltd"))
        self.api.force_authenticate(user=User.objects.create_superuser(email="steve@test.local", password="x"))

    def test_host_and_new_types_are_saved(self):
        for t in ("application", "staging", "email_gateway", "sms_gateway", "deployment"):
            r = self.api.post(
                ACCESS,
                {"project": self.project.id, "access_type": t, "label": f"L-{t}", "host": "10.0.0.5"},
                format="json", **H,
            )
            self.assertEqual(r.status_code, 201, r.content)
            self.assertEqual(r.json()["host"], "10.0.0.5")
            self.assertEqual(r.json()["access_type"], t)

    def test_bad_type_is_rejected(self):
        r = self.api.post(
            ACCESS, {"project": self.project.id, "access_type": "nope", "label": "X"}, format="json", **H
        )
        self.assertEqual(r.status_code, 400)


class TechnicalToAccessTests(TestCase):
    def setUp(self):
        self.project = Project.objects.create(name="Safgo", client=Client.objects.create(name="Safgo Ltd"))

    def test_record_becomes_rows_and_rerun_adds_nothing(self):
        ProjectTechnicalRecord.objects.create(
            project=self.project, domain_name="safgo.co.ke", application_url="https://safgo.co.ke",
            server_ip="10.0.0.5", server_name="web1", hosting_provider="Hetzner",
            hosting_panel="CyberPanel", database="safgo_db", technology_stack="Django",
            deployment_method="rsync", documentation_url="https://docs.example.com",
            credentials_reference="Bitwarden: Safgo",
        )
        MIG.forward(django_apps, None)
        labels = set(ProjectAccess.objects.filter(project=self.project).values_list("label", flat=True))
        self.assertEqual(
            labels, {"Domain", "Production site", "Server", "CyberPanel", "Database", "Deployment & docs"}
        )
        server = ProjectAccess.objects.get(project=self.project, label="Server")
        self.assertEqual(server.host, "10.0.0.5")
        self.assertIn("Hetzner", server.notes)
        domain = ProjectAccess.objects.get(project=self.project, label="Domain")
        self.assertEqual(domain.credentials_reference, "Bitwarden: Safgo")
        MIG.forward(django_apps, None)
        self.assertEqual(ProjectAccess.objects.filter(project=self.project).count(), 6)
        self.assertEqual(ProjectTechnicalRecord.objects.filter(project=self.project).count(), 1)

    def test_existing_label_is_not_duplicated(self):
        ProjectAccess.objects.create(project=self.project, label="Domain")
        ProjectTechnicalRecord.objects.create(project=self.project, domain_name="safgo.co.ke")
        MIG.forward(django_apps, None)
        self.assertEqual(ProjectAccess.objects.filter(project=self.project, label="Domain").count(), 1)

    def test_empty_record_makes_no_rows(self):
        ProjectTechnicalRecord.objects.create(project=self.project)
        MIG.forward(django_apps, None)
        self.assertEqual(ProjectAccess.objects.filter(project=self.project).count(), 0)
