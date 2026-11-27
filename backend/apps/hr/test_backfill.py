from datetime import date
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import patch

from django.db import connection, transaction
from django.db.migrations.loader import MigrationLoader
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.organization.models import Department

from .models import EmployeePrivate, EmploymentRecord
from .test_models import TEST_KEY, make_profile

migration = import_module("apps.hr.migrations.0003_backfill_employment_and_private")


class EmploymentBackfillTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.department = Department.objects.create(name="Engineering")
        cls.supervisor = make_profile(31, job_title="Legacy supervisor")
        cls.employee = make_profile(
            32,
            date_hired=date(2024, 1, 2),
            department=cls.department,
            supervisor=cls.supervisor.user,
            employment_type="contractor",
            employment_status="on_leave",
        )

    def run_backfill(self):
        historical_apps = MigrationLoader(connection).project_state(
            ("hr", "0002_employment_and_private")
        ).apps
        with transaction.atomic():
            migration.backfill(historical_apps, SimpleNamespace(connection=connection))

    @override_settings(SECRETS_ENCRYPTION_KEY=TEST_KEY)
    def test_backfills_history_and_protected_id(self):
        self.employee.national_id = "ab 123456"
        self.employee.save(update_fields=["national_id"])
        self.run_backfill()

        record = EmploymentRecord.objects.get(employee=self.employee)
        self.assertEqual(record.effective_from, self.employee.date_hired)
        self.assertEqual(record.department_id, self.department.pk)
        self.assertEqual(record.supervisor_id, self.supervisor.user_id)
        self.assertEqual((record.employment_type, record.status, record.reason), ("contractor", "on_leave", "hired"))
        self.assertEqual(
            EmploymentRecord.objects.get(employee=self.supervisor).effective_from,
            timezone.localdate(self.supervisor.created_at),
        )
        private = EmployeePrivate.with_identifier("national_id", "AB123456").get()
        self.assertEqual(private.get_secret("national_id"), "ab 123456")
        self.assertEqual(private.national_id_last4, "3456")
        self.assertFalse(EmployeePrivate.objects.filter(employee=self.supervisor).exists())
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.national_id, "ab 123456")

    @override_settings(SECRETS_ENCRYPTION_KEY="")
    @patch.dict("os.environ", {"SECRETS_ENCRYPTION_KEY": ""})
    def test_missing_key_rolls_back_when_id_exists(self):
        self.employee.national_id = "123456"
        self.employee.save(update_fields=["national_id"])
        with self.assertRaisesRegex(RuntimeError, "SECRETS_ENCRYPTION_KEY is required"):
            self.run_backfill()
        self.assertFalse(EmploymentRecord.objects.exists())
        self.assertFalse(EmployeePrivate.objects.exists())

    @override_settings(SECRETS_ENCRYPTION_KEY="")
    @patch.dict("os.environ", {"SECRETS_ENCRYPTION_KEY": ""})
    def test_no_key_needed_when_ids_are_blank(self):
        self.run_backfill()
        self.assertEqual(EmploymentRecord.objects.count(), 2)
        self.assertFalse(EmployeePrivate.objects.exists())

    @override_settings(SECRETS_ENCRYPTION_KEY=TEST_KEY)
    def test_duplicate_ids_fail_without_exposing_the_id(self):
        self.employee.national_id = "123 456"
        self.employee.save(update_fields=["national_id"])
        self.supervisor.national_id = "123456"
        self.supervisor.save(update_fields=["national_id"])

        with self.assertRaisesRegex(RuntimeError, "^Duplicate national IDs must be resolved"):
            self.run_backfill()
        self.assertFalse(EmploymentRecord.objects.exists())
        self.assertFalse(EmployeePrivate.objects.exists())
