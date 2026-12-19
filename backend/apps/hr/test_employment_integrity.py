from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework import serializers
from rest_framework.test import APITestCase

from apps.organization.models import Department, Skill
from apps.organization.serializers import EmployeeProfileSerializer

from .models import Position
from .services import add_employment_record, employment_as_of
from .test_models import make_profile


class TeamEmploymentBoundaryTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.today = timezone.localdate()
        cls.operator = make_profile(701).user
        cls.operator.is_superuser = True
        cls.operator.save(update_fields=["is_superuser"])
        cls.employee = make_profile(702, date_hired=cls.today, job_title="Legacy title")
        cls.team = Department.objects.create(name="Engineering")
        cls.other = Department.objects.create(name="Operations")
        cls.record = add_employment_record(
            cls.employee, effective_from=cls.today, department=cls.team,
            supervisor=cls.operator, reason="hired", recorded_by=cls.operator,
        )
        cls.employee.refresh_from_db()
        cls.url = reverse("employee-profile-detail", args=[cls.employee.pk])

    def setUp(self):
        self.client.force_authenticate(self.operator)

    def test_direct_edits_and_mixed_payloads_are_rejected_atomically(self):
        changes = {
            "department": self.other.pk, "job_title": "Replacement", "supervisor": None,
            "employment_type": "intern", "employment_status": "terminated",
            "date_hired": None, "date_ended": self.today.isoformat(),
        }
        for field, value in changes.items():
            with self.subTest(field=field):
                response = self.client.patch(
                    self.url, {field: value, "specialization": "Should not persist"}, format="json"
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.data)
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.specialization, "")
        self.assertEqual(self.employee.job_title, "Legacy title")
        self.assertEqual(self.employee.employment_records.get(), self.record)

    def test_unchanged_employment_values_allow_skill_and_profile_changes(self):
        skill = Skill.objects.create(name="Design")
        response = self.client.patch(self.url, {
            "department": self.team.pk, "supervisor": self.operator.pk,
            "job_title": "Legacy title", "employment_type": "full_time",
            "employment_status": "active", "date_hired": self.today.isoformat(),
            "date_ended": None, "skill_ids": [skill.pk], "specialization": "Design",
        }, format="json")
        self.assertEqual(response.status_code, 200)
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.specialization, "Design")
        self.assertEqual(self.employee.skills.get(), skill)
        self.assertEqual(self.employee.employment_records.count(), 1)

    def test_stale_partial_save_preserves_intervening_transfer(self):
        edit = EmployeeProfileSerializer(self.employee, data={"specialization": "Planning"}, partial=True)
        edit.is_valid(raise_exception=True)
        position = Position.objects.create(title="Planner", department=self.other)
        transfer = add_employment_record(
            self.employee, effective_from=self.today, reason="transfer", department=self.other,
            position=position, supervisor=self.operator, recorded_by=self.operator,
        )
        edit.save()
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.department, self.other)
        self.assertEqual(self.employee.job_title, "Planner")
        self.assertEqual(self.employee.specialization, "Planning")
        self.assertEqual(employment_as_of(self.employee), transfer)
        self.assertEqual(self.employee.employment_records.count(), 2)

    def test_stale_explicit_values_are_checked_again_at_save(self):
        edit = EmployeeProfileSerializer(self.employee, data={"department": self.team.pk}, partial=True)
        edit.is_valid(raise_exception=True)
        add_employment_record(
            self.employee, effective_from=self.today, reason="transfer", department=self.other,
        )
        with self.assertRaises(serializers.ValidationError):
            edit.save()
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.department, self.other)

    def test_future_record_cannot_be_applied_early_via_team(self):
        add_employment_record(
            self.employee, effective_from=self.today + timedelta(days=1),
            reason="transfer", department=self.other,
        )
        response = self.client.patch(self.url, {"department": self.other.pk}, format="json")
        self.assertEqual(response.status_code, 400)
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.department, self.team)
        self.assertEqual(employment_as_of(self.employee), self.record)

    def test_profile_without_history_keeps_legacy_edit_path(self):
        legacy = make_profile(703)
        url = reverse("employee-profile-detail", args=[legacy.pk])
        response = self.client.patch(url, {"job_title": "Coordinator"}, format="json")
        self.assertEqual(response.status_code, 200)
        legacy.refresh_from_db()
        self.assertEqual(legacy.job_title, "Coordinator")
        self.assertFalse(legacy.employment_records.exists())
