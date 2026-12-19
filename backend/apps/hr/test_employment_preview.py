from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import Department, EmployeeProfile

from .models import EmploymentRecord, Position
from .services import add_employment_record


class EmploymentPreviewTests(APITestCase):
    @staticmethod
    def operator(name, *codes):
        user = User.objects.create(email=f"{name}@example.test")
        role = Role.objects.create(name=f"Preview {name}")
        for code in codes:
            RolePermission.objects.create(role=role, code=f"people.{code}")
        user.roles.add(role)
        return user

    @classmethod
    def setUpTestData(cls):
        cls.today = timezone.localdate()
        cls.later = cls.today + timedelta(days=10)
        cls.editor = cls.operator("editor", "view_records", "edit_records")
        cls.reader = cls.operator("reader", "view_records")
        cls.blind = cls.operator("blind", "edit_records")
        cls.person = EmployeeProfile.objects.create(
            user=cls.reader, employee_id="PRE-01", job_title="Legacy title", date_hired=cls.today,
            emergency_contact_name="Private fixture",
        )
        cls.manager = EmployeeProfile.objects.create(user=cls.blind, employee_id="PRE-02")
        add_employment_record(cls.manager, effective_from=cls.today, reason="hired")
        cls.team = Department.objects.create(name="Preview Engineering")
        cls.other = Department.objects.create(name="Preview Operations")
        cls.position = Position.objects.create(title="Engineer", department=cls.team)
        cls.base = add_employment_record(
            cls.person, effective_from=cls.today, reason="hired", department=cls.team,
            employment_type="part_time", supervisor=cls.manager.user,
        )
        cls.person.refresh_from_db()
        cls.url = reverse("people-employee-employment-preview", args=[cls.person.pk])

    def setUp(self):
        self.client.force_authenticate(self.editor)

    def preview(self, **changes):
        payload = {"effective_from": self.today.isoformat(), **changes}
        return self.client.post(self.url, payload, format="json")

    def test_requires_both_permissions_and_active_account(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.preview(position=self.position.pk).status_code, 401)
        self.editor.is_active = False
        for user in (self.reader, self.blind, self.editor):
            self.client.force_authenticate(user)
            self.assertEqual(self.preview(position=self.position.pk).status_code, 403)

    def test_position_comparison_preserves_legacy_title_and_does_not_write(self):
        result = self.preview(position=self.position.pk)
        self.assertEqual(result.status_code, 200)
        self.assertIn("no-store", result["Cache-Control"])
        self.assertEqual(result.data["before"]["job_title"], "Legacy title")
        self.assertIsNone(result.data["before"]["position"])
        self.assertTrue(result.data["warnings"])
        self.assertEqual(result.data["after"]["job_title"], "Engineer")
        self.assertEqual(result.data["after"]["employment_type"], "part_time")
        self.assertEqual(result.data["after"]["supervisor"], self.manager.user_id)
        self.assertEqual(result.data["changed_fields"], ["position"])
        self.assertNotIn("Private fixture", result.content.decode())
        self.assertNotIn("example.test", result.content.decode())
        self.person.refresh_from_db()
        self.assertEqual(self.person.job_title, "Legacy title")
        self.assertEqual(self.person.employment_records.get(), self.base)

    def test_employee_and_workflow_fields_cannot_be_injected(self):
        for field in ("employee", "status", "recorded_by", "approved_by", "note", "date_of_birth"):
            with self.subTest(field=field):
                self.assertEqual(self.preview(position=self.position.pk, **{field: 1}).status_code, 400)

    def test_rejects_unchanged_invalid_and_stale_proposals(self):
        for values in (
            {}, {"department": self.team.pk}, {"employment_type": "invalid"},
            {"base_record_id": self.base.pk + 1, "employment_type": "intern"},
            {"effective_from": (self.today - timedelta(days=1)).isoformat(), "supervisor": None},
            {"department": self.other.pk, "position": self.position.pk},
            {"supervisor": self.person.user_id}, {"supervisor": self.editor.pk},
        ):
            with self.subTest(values=values):
                self.assertEqual(self.preview(**values).status_code, 400)
        self.position.is_active = False
        self.position.save(update_fields=["is_active"])
        self.assertEqual(self.preview(position=self.position.pk).status_code, 400)

    def test_same_day_correction_wins_and_explicit_null_clears_supervisor(self):
        latest = add_employment_record(
            self.person, effective_from=self.today, reason="correction", department=self.team,
            position=self.position, supervisor=self.manager.user, employment_type="contractor",
        )
        result = self.preview(supervisor=None)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["base_record_id"], latest.pk)
        self.assertEqual(result.data["before"]["employment_type"], "contractor")
        self.assertIsNone(result.data["after"]["supervisor"])
        self.assertEqual(result.data["changed_fields"], ["supervisor"])
        self.assertEqual(self.preview(department=self.other.pk).status_code, 400)

    def test_compares_at_effective_date_and_reports_later_record(self):
        future = add_employment_record(
            self.person, effective_from=self.later, reason="transfer", department=self.other,
        )
        now = self.preview(employment_type="intern")
        self.assertEqual(now.data["next_record_on"], self.later.isoformat())
        self.assertEqual(now.data["before"]["department"], self.team.pk)
        later = self.preview(effective_from=self.later.isoformat(), employment_type="intern")
        self.assertEqual(later.data["base_record_id"], future.pk)
        self.assertEqual(later.data["before"]["department"], self.other.pk)
        self.assertIsNone(later.data["next_record_on"])
        self.person.refresh_from_db()
        self.assertEqual(self.person.department, self.team)

    def test_future_reporting_cycle_and_terminated_supervisor(self):
        alternate = EmployeeProfile.objects.create(user=self.editor, employee_id="PRE-03")
        add_employment_record(alternate, effective_from=self.today, reason="hired", supervisor=self.manager.user)
        self.assertEqual(self.preview(supervisor=alternate.user_id).status_code, 200)
        add_employment_record(
            self.manager, effective_from=self.later, reason="transfer", supervisor=self.person.user,
        )
        self.assertEqual(self.preview(supervisor=alternate.user_id, effective_from=self.later.isoformat()).status_code, 400)
        add_employment_record(alternate, effective_from=self.later, reason="left", status="terminated")
        self.assertEqual(self.preview(supervisor=alternate.user_id, effective_from=self.later.isoformat()).status_code, 400)

    def test_no_history_or_ended_employment(self):
        self.url = reverse("people-employee-employment-preview", args=[self.manager.pk])
        EmploymentRecord.objects.create(
            employee=self.manager, effective_from=self.later, reason="left", status="terminated",
        )
        self.assertEqual(self.preview(effective_from=self.later.isoformat(), employment_type="intern").status_code, 400)
        empty = EmployeeProfile.objects.create(user=self.editor, employee_id="PRE-04")
        self.url = reverse("people-employee-employment-preview", args=[empty.pk])
        self.assertEqual(self.preview(employment_type="intern").status_code, 400)

    def test_employment_options_require_editor_without_hiring_or_account_data(self):
        url = reverse("people-employee-employment-options", args=[self.person.pk])
        for user in (self.reader, self.blind):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_authenticate(self.editor)
        Position.objects.create(title="Inactive", department=self.team, is_active=False)
        result = self.client.get(url)
        self.assertEqual(result.status_code, 200)
        self.assertIn("no-store", result["Cache-Control"])
        self.assertEqual(result.data["effective_from"], self.today.isoformat())
        self.assertEqual(result.data["positions"], [
            {"id": self.position.pk, "title": "Engineer", "department": self.team.pk},
        ])
        self.assertIn({"id": self.other.pk, "name": self.other.name}, result.data["departments"])
        self.assertEqual([s["id"] for s in result.data["supervisors"]], [self.manager.user_id])
        self.assertEqual(set(result.data["supervisors"][0]), {"id", "name", "employee_id"})
        self.assertNotIn("accounts", result.data)
        self.assertNotIn("example.test", result.content.decode())
        self.assertNotIn("Private fixture", result.content.decode())

    def test_options_respect_effective_date_and_same_day_order(self):
        url = reverse("people-employee-employment-options", args=[self.person.pk])
        add_employment_record(self.manager, effective_from=self.later, reason="left", status="terminated")
        self.assertEqual(self.client.get(url, {"effective_from": "invalid"}).status_code, 400)
        self.assertEqual(len(self.client.get(url).data["supervisors"]), 1)
        params = {"effective_from": self.later.isoformat()}
        self.assertEqual(self.client.get(url, params).data["supervisors"], [])
        add_employment_record(self.manager, effective_from=self.later, reason="correction")
        self.assertEqual(len(self.client.get(url, params).data["supervisors"]), 1)
