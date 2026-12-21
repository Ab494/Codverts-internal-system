from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.audit.models import AuditLog
from apps.organization.models import Department, EmployeeProfile

from .models import Position, PositionCapacity
from .position_lifecycle import create_position
from .services import add_employment_record
from .test_employment_approvals import FlowFixture, operator


class LifecycleTests(APITestCase):
    def setUp(self):
        self.manager = operator("manager", "manage_positions", "view_records")
        self.client.force_authenticate(self.manager)
        self.team = Department.objects.create(name="Technical")
        self.job = Position.objects.create(title="Software Engineer", department=self.team)
        self.person = EmployeeProfile.objects.create(user=self.manager, employee_id="LIFE-1")
        self.today = timezone.localdate()

    def add(self, **data):
        return self.client.post(reverse("people-position-add"), data, format="json")

    def change(self, op, **data):
        payload = {"updated_at": self.job.updated_at.isoformat(), "reason": "Staffing review", **data}
        return self.client.post(reverse("people-position-" + op, args=[self.job.pk]), payload, format="json")

    def record(self, day=0, job=None):
        return add_employment_record(
            self.person, effective_from=self.today + timedelta(days=day), reason="correction",
            position=job, department=self.team,
        )

    def test_department_options_include_empty_departments_before_first_position(self):
        empty = Department.objects.create(name="Engineering")
        url = reverse("people-position-departments")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(set(response.data), {"departments"})
        rows = response.data["departments"]
        self.assertIn({"id": empty.pk, "name": empty.name}, rows)
        self.assertIn({"id": self.team.pk, "name": self.team.name}, rows)
        self.assertFalse(Position.objects.filter(department=empty).exists())
        added = self.add(title="Engineer", department=empty.pk)
        self.assertEqual(added.status_code, 201, added.data)
        self.assertEqual(added.data["department"], empty.pk)

    def test_position_department_options_require_both_grants(self):
        url = reverse("people-position-departments")
        for code in ("manage_positions", "view_records"):
            self.client.force_authenticate(operator(code, code))
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_explicit_scope_normalization_and_hiring_reuse(self):
        self.assertEqual(self.add(title="Planner").status_code, 400)
        row = self.add(title="  software   ENGINEER ", department=None)
        self.assertEqual(row.status_code, 201)
        self.assertEqual(row.data["title"], "software ENGINEER")
        self.assertIsNone(row.data["authorized_headcount"])
        self.assertEqual(self.add(title="Software Engineer", department=None).status_code, 400)
        self.assertEqual(self.add(title="software   engineer", department=self.team.pk).status_code, 400)
        reused = create_position(self.manager, title="Software engineer", department=self.team, hiring=True)
        self.assertEqual(self.job, reused)
        self.assertEqual(Position.objects.count(), 2)

    def test_permissions_and_unexpected_fields(self):
        self.assertEqual(self.change("edit", is_active=False).status_code, 400)
        self.assertEqual(self.change("deactivate", reason="  ").status_code, 400)
        self.assertEqual(self.add(title="New", department=None, authorized_headcount=10).status_code, 400)
        for code in ("manage_positions", "view_records"):
            self.client.force_authenticate(operator(code, code))
            self.assertEqual(self.add(title="New", department=None).status_code, 403)
            self.assertEqual(self.change("deactivate").status_code, 403)

    def test_stale_edit_and_audit(self):
        result = self.change("edit", title="Developer", department=None, description="Internal notes")
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["position_code"], self.job.position_code)
        self.assertEqual(self.change("deactivate").status_code, 409)
        self.job.refresh_from_db()
        self.assertTrue(self.job.is_active)
        log = AuditLog.objects.get(model_label="hr.Position", object_id=str(self.job.pk))
        self.assertEqual(log.actor, self.manager)
        self.assertEqual(log.changes["title"]["old"], "Software Engineer")
        self.assertNotIn("Internal notes", str(log.changes))

    def test_deactivate_reactivate_no_delete(self):
        self.assertEqual(self.change("deactivate").status_code, 200)
        self.job.refresh_from_db()
        self.assertFalse(self.job.is_active)
        self.assertEqual(self.change("edit", title="Developer").status_code, 409)
        self.assertEqual(self.add(title=self.job.title, department=self.team.pk).status_code, 400)
        self.assertEqual(self.change("reactivate").status_code, 200)
        self.assertEqual(self.client.delete(reverse("people-position-detail", args=[self.job.pk])).status_code, 405)

    def test_assignments_and_history(self):
        self.record(-1, self.job)
        self.assertEqual(self.change("deactivate").status_code, 409)
        self.record()
        self.assertEqual(self.change("edit", title="Developer").status_code, 409)
        self.assertEqual(self.change("edit", department=None).status_code, 409)
        self.assertEqual(self.change("edit", description="Updated").status_code, 200)
        self.job.refresh_from_db()
        self.assertEqual(self.change("deactivate").status_code, 200)

    def test_scheduled_and_superseded_assignment(self):
        self.record(5, self.job)
        self.assertEqual(self.change("deactivate").status_code, 409)
        self.record(5)
        self.assertEqual(self.change("deactivate").status_code, 200)

    def test_capacity_history_protects_identity(self):
        PositionCapacity.objects.create(position=self.job, version=1, authorized_headcount=2,
                                        recorded_by=self.manager, reason="Plan")
        self.assertEqual(self.change("edit", title="New title").status_code, 409)

    def test_audit_failure_rolls_back(self):
        with patch("apps.hr.position_lifecycle._audit", side_effect=RuntimeError("Unavailable")):
            with self.assertRaises(RuntimeError):
                self.change("deactivate")
        self.job.refresh_from_db()
        self.assertTrue(self.job.is_active)


class PositionReviewTests(FlowFixture, APITestCase):
    def test_draft_identity_and_review_hold(self):
        job = Position.objects.create(title="Lead")
        manager = operator("planner", "manage_positions", "view_records")
        self.data.update(kind="position", proposal={
            "effective_from": (self.base.effective_from + timedelta(days=1)).isoformat(),
            "base_record_id": self.base.pk, "position": job.pk,
        })
        self.pk = self.create()
        data = {"updated_at": job.updated_at.isoformat(), "reason": "Update"}
        self.assertEqual(self.post(manager, reverse("people-position-edit", args=[job.pk]),
                                   title="New", **data).status_code, 409)
        submission = self.pending()
        url = reverse("people-position-deactivate", args=[job.pk])
        self.assertEqual(self.post(manager, url, **data).status_code, 409)
        self.assertEqual(self.decide(submission).data["application_status"], "scheduled")
        self.assertEqual(self.post(manager, url, **data).status_code, 409)
