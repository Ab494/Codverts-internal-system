from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.organization.models import EmployeeProfile

from .models import EmploymentRecord, Position
from .test_employment_approvals import operator


class AssignmentTests(APITestCase):
    def setUp(self):
        self.reader = operator("roster", "view_records", "manage_positions")
        self.planner = operator("planner", "view_records", "manage_positions", "view_employment_requests")
        self.client.force_authenticate(self.reader)
        self.person = EmployeeProfile.objects.create(user=self.reader, employee_id="STAFF-1")
        self.job = Position.objects.create(title="Engineer")
        self.other = Position.objects.create(title="Lead")
        self.today = timezone.localdate()
        self.url = reverse("people-position-assignments", args=[self.job.pk])

    def record(self, offset, job, status="active"):
        EmploymentRecord.objects.create(employee=self.person, position=job, status=status,
                                        reason="correction", effective_from=self.today + timedelta(days=offset))

    def rows(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("no-store", response["Cache-Control"])
        detail = self.client.get(reverse("people-position-detail", args=[self.job.pk]))
        self.assertEqual(response.data["count"], detail.data["current_assignments"])
        return response.data["results"]

    def test_continuity_and_corrections(self):
        self.record(-8, self.job)
        self.record(-4, self.other)
        self.record(-3, self.job)
        self.record(-1, self.other)
        self.record(-1, self.job, "on_leave")
        self.record(0, self.job, "suspended")
        row, = self.rows()
        self.assertEqual(row["assigned_since"], (self.today - timedelta(days=3)).isoformat())
        self.assertEqual(row["employee"], self.person.pk)
        self.assertEqual(set(row), {"employee", "staff_number", "name", "department", "status",
                                    "employment_type", "assigned_since"})
        self.assertNotIn(self.reader.email, str(row))
        self.record(0, None)
        self.assertEqual(self.rows(), [])

    def test_terminated_and_future_only(self):
        self.record(-2, self.job)
        self.record(0, self.job, "terminated")
        self.record(1, self.job)
        self.assertEqual(self.rows(), [])

    def test_only_planners_get_next_effective_move(self):
        self.record(0, self.job)
        self.record(1, self.other)
        self.record(1, self.job)
        self.record(2, self.other)
        self.record(3, None, "terminated")
        self.assertNotIn("next_move", self.rows()[0])
        self.client.force_authenticate(self.planner)
        row, = self.rows()
        self.assertEqual(row["move_date"], (self.today + timedelta(days=2)).isoformat())
        self.assertEqual(row["next_move"], "Move to Lead")

    def test_grants_and_read_only(self):
        self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 405)
        for grant in ("manage_positions", "view_records"):
            self.client.force_authenticate(operator(grant, grant))
            self.assertEqual(self.client.get(self.url).status_code, 403)
        self.reader.is_active = False
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.get(self.url).status_code, 403)
