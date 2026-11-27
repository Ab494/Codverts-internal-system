from datetime import date, timedelta
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.organization.models import Department, EmployeeProfile

from .models import EmploymentRecord, Position
from .services import add_employment_record, apply_due_records, employment_as_of
from .test_models import make_profile


class EmploymentServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.employee = make_profile(21, job_title="Legacy title")
        cls.department = Department.objects.create(name="Engineering")
        cls.position = Position.objects.create(title="Engineer", department=cls.department)
        cls.supervisor = make_profile(22).user

    def test_lookup_uses_effective_date_then_latest_id(self):
        first = EmploymentRecord.objects.create(
            employee=self.employee, effective_from=date(2026, 1, 1), reason="hired"
        )
        correction = EmploymentRecord.objects.create(
            employee=self.employee, effective_from=date(2026, 1, 1), reason="correction"
        )
        future = EmploymentRecord.objects.create(
            employee=self.employee, effective_from=date(2026, 4, 1), reason="promotion"
        )
        self.assertIsNone(employment_as_of(self.employee, date(2025, 12, 31)))
        self.assertEqual(employment_as_of(self.employee, first.effective_from), correction)
        self.assertEqual(employment_as_of(self.employee, future.effective_from), future)

    def test_add_applies_current_record_and_defers_future_record(self):
        today = timezone.localdate()
        tomorrow = today + timedelta(days=1)
        add_employment_record(
            self.employee,
            effective_from=today,
            reason="hired",
            department=self.department,
            position=self.position,
            supervisor=self.supervisor,
            employment_type=EmployeeProfile.EmploymentType.CONTRACTOR,
        )
        add_employment_record(self.employee, effective_from=tomorrow, reason="left", status="terminated")

        self.employee.refresh_from_db()
        self.assertEqual(self.employee.department, self.department)
        self.assertEqual(self.employee.supervisor, self.supervisor)
        self.assertEqual(self.employee.employment_type, "contractor")
        self.assertEqual(self.employee.employment_status, "active")
        self.assertEqual(self.employee.job_title, "Engineer")
        self.assertEqual(apply_due_records(self.employee, today), 0)

        self.assertEqual(apply_due_records(today=tomorrow), 1)
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.employment_status, "terminated")
        self.assertEqual(self.employee.job_title, "Engineer")
        self.assertIsNone(self.employee.department_id)
        self.assertIsNone(self.employee.supervisor_id)
        self.assertEqual(apply_due_records(today=tomorrow), 0)

    def test_invalid_record_leaves_history_unchanged(self):
        with self.assertRaises(ValidationError):
            add_employment_record(
                self.employee,
                effective_from=timezone.localdate(),
                reason="hired",
                supervisor=self.employee.user,
            )
        self.assertFalse(self.employee.employment_records.exists())

    def test_command_reports_changed_profiles(self):
        EmploymentRecord.objects.create(
            employee=self.employee,
            effective_from=timezone.localdate(),
            reason="hired",
            position=self.position,
        )
        output = StringIO()
        call_command("apply_employment_changes", stdout=output)
        self.assertEqual(output.getvalue().strip(), "Updated employee profiles: 1")
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.job_title, "Engineer")
