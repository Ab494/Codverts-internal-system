from datetime import timedelta

from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import EmploymentRecord, Position, PositionCapacity
from .services import add_employment_record
from .test_employment_approvals import FlowFixture, operator


class CapacityTests(APITestCase):
    def setUp(self):
        self.manager = operator("capacity", "view_records", "manage_positions")
        self.client.force_authenticate(self.manager)
        self.job = Position.objects.create(title="Planner")
        self.change = reverse("people-position-capacity", args=[self.job.pk])
        self.history = reverse("people-position-capacity-history", args=[self.job.pk])
        self.detail = reverse("people-position-detail", args=[self.job.pk])
        self.payload = {"authorized_headcount": 4, "version": 0, "reason": "Annual plan"}

    def save(self, **changes):
        return self.client.post(self.change, {**self.payload, **changes}, format="json")

    def test_code_survives_rename_and_can_be_searched(self):
        code = self.job.position_code
        self.job.title = "Workforce planner"
        self.job.save()
        Position.objects.create(title="Analyst")
        rows = self.client.get(reverse("people-position-list"), {"search": code.lower()}).data["results"]
        self.assertEqual([r["position_code"] for r in rows], [code])

    def test_unset_zero_and_clear_are_distinct(self):
        row = self.client.get(self.detail).data
        self.assertEqual(row["position_code"], f"POS-{self.job.pk:06d}")
        self.assertEqual(row["capacity_version"], 0)
        for field in ("authorized_headcount", "vacant", "over_capacity"):
            self.assertIsNone(row[field])
        self.assertEqual(self.save(authorized_headcount=0).status_code, 201)
        self.assertEqual(self.client.get(self.detail).data["vacant"], 0)
        self.assertEqual(self.save(version=1).status_code, 201)
        self.assertEqual(self.client.get(self.detail).data["vacant"], 4)
        self.assertEqual(self.save(version=2, authorized_headcount=None).status_code, 201)
        self.assertIsNone(self.client.get(self.detail).data["vacant"])
        rows = self.client.get(self.history).data["results"]
        self.assertEqual([r["authorized_headcount"] for r in rows], [None, 4, 0])
        self.assertEqual([r["version"] for r in rows], [3, 2, 1])
        self.assertTrue(all(r["recorded_by"] == self.manager.pk for r in rows))
        self.assertEqual(rows[0]["reason"], "Annual plan")

    def test_history_includes_current_actor_name_without_email_fallback(self):
        self.manager.first_name = ""
        self.manager.last_name = ""
        self.manager.save(update_fields=["first_name", "last_name"])
        saved = self.save()
        self.assertEqual(saved.status_code, 201)
        self.assertEqual(saved.data["recorded_by_name"], "")
        self.assertEqual(saved.data["recorded_by"], self.manager.pk)
        self.manager.first_name = "Amina"
        self.manager.last_name = "Otieno"
        self.manager.save(update_fields=["first_name", "last_name"])
        history = self.client.get(self.history)
        self.assertEqual(history.status_code, 200)
        row = history.data["results"][0]
        self.assertEqual(row["recorded_by_name"], "Amina Otieno")
        self.assertEqual(row["recorded_by"], self.manager.pk)
        self.assertNotIn(self.manager.email, str(row))

    def test_stale_and_unchanged_writes_preserve_audit(self):
        self.assertEqual(self.save().status_code, 201)
        self.assertEqual(self.save(authorized_headcount=3).status_code, 409)
        self.assertEqual(self.save(version=1).status_code, 400)
        self.assertEqual(PositionCapacity.objects.count(), 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            PositionCapacity.objects.create(position=self.job, recorded_by=self.manager, version=1,
                                            reason="Duplicate", authorized_headcount=2)

    def test_validation_and_permissions(self):
        for changes in ({"authorized_headcount": -1}, {"authorized_headcount": 1.5},
                        {"reason": "  "}, {"recorded_by": 123}, {"position": 3}):
            self.assertEqual(self.save(**changes).status_code, 400)
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.assertEqual(self.client.get(reverse("people-position-list"), {"project_on": tomorrow}).status_code, 403)
        for name, code in (("read", "view_records"), ("manage", "manage_positions")):
            self.client.force_authenticate(operator(name, code))
            self.assertEqual(self.save().status_code, 403)
            self.assertEqual(self.client.get(self.history).status_code, 403)
        self.assertFalse(PositionCapacity.objects.exists())


class ProjectionTests(FlowFixture, APITestCase):
    def setUp(self):
        super().setUp()
        self.planner = operator("plan", "manage_positions", "view_records", "view_employment_requests")
        self.source = Position.objects.create(title="Associate")
        self.target = Position.objects.create(title="Lead")
        self.today = self.base.effective_from
        self.tomorrow = self.today + timedelta(days=1)
        self.base = add_employment_record(
            self.person, effective_from=self.today, reason="position", position=self.source,
        )
        self.data.update(kind="promotion", proposal={
            "position": self.target.pk, "effective_from": self.tomorrow.isoformat(), "base_record_id": self.base.pk,
        })
        self.pk = self.create()
        self.url = reverse("people-position-list")

    def plan(self, day=None):
        self.client.force_authenticate(self.planner)
        response = self.client.get(self.url, {"project_on": (day or self.tomorrow).isoformat()})
        self.assertEqual(response.status_code, 200, response.data)
        return {r["id"]: r for r in response.data["results"]}

    def test_current_occupant_shows_only_eligible_approval(self):
        url = reverse("people-position-assignments", args=[self.source.pk])

        def occupant():
            self.client.force_authenticate(self.planner)
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            return response.data["results"][0]

        self.assertIsNone(occupant()["next_move"])
        submission = self.pending()
        self.assertIsNone(occupant()["next_move"])
        self.assertEqual(self.decide(submission).status_code, 200)
        self.assertEqual(occupant()["next_move"], "Approved move to Lead")
        self.assertEqual(occupant()["move_date"], self.tomorrow.isoformat())
        add_employment_record(self.person, effective_from=self.today, reason="correction", position=self.source)
        self.assertIsNone(occupant()["next_move"])

    def test_draft_pending_and_approved_move(self):
        PositionCapacity.objects.create(position=self.source, version=1, authorized_headcount=0,
                                        recorded_by=self.planner, reason="Reorganization")
        PositionCapacity.objects.create(position=self.target, version=1, authorized_headcount=3,
                                        recorded_by=self.planner, reason="Expansion")
        self.assertEqual(self.plan()[self.target.pk]["projection"]["incoming"], 0)
        submission = self.pending()
        self.assertEqual(self.plan()[self.target.pk]["projection"]["incoming"], 0)
        self.assertEqual(self.decide(submission).data["application_status"], "scheduled")
        rows = self.plan()
        old, new = rows[self.source.pk], rows[self.target.pk]
        self.assertEqual((old["over_capacity"], old["vacant"], old["current_assignments"]), (1, 0, 1))
        self.assertEqual(old["projection"]["outgoing"], 1)
        self.assertEqual(old["projection"]["occupied"], 0)
        self.assertEqual(new["current_assignments"], 0)
        self.assertEqual(new["projection"]["incoming"], 1)
        self.assertEqual(new["projection"]["vacant"], 2)
        self.assertEqual(EmploymentRecord.objects.filter(employee=self.person).count(), 2)

    def assert_reviewer_excluded(self):
        rows = self.plan()
        self.assertEqual(rows[self.source.pk]["projection"]["occupied"], 1)
        self.assertEqual(rows[self.target.pk]["projection"]["incoming"], 0)
        url = reverse("people-position-assignments", args=[self.source.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNone(response.data["results"][0]["next_move"])

    def test_inactive_approver_excluded_from_both_views(self):
        self.assertEqual(self.decide(self.pending()).status_code, 200)
        self.primary.is_active = False
        self.primary.save(update_fields=["is_active"])
        self.assert_reviewer_excluded()

    def test_revoked_approver_excluded_from_both_views(self):
        self.assertEqual(self.decide(self.pending()).status_code, 200)
        self.primary.roles.clear()
        self.assert_reviewer_excluded()

    def test_changed_base_excludes_stale_approval(self):
        self.assertEqual(self.decide(self.pending()).status_code, 200)
        add_employment_record(self.person, effective_from=self.today, reason="correction", position=self.source)
        self.assertEqual(self.plan()[self.target.pk]["projection"]["incoming"], 0)

    def test_later_record_wins_and_counts_net_movement(self):
        later = self.tomorrow + timedelta(days=1)
        add_employment_record(self.person, effective_from=self.tomorrow, reason="position", position=self.target)
        add_employment_record(self.person, effective_from=later, reason="left", status="terminated")
        self.assertEqual(self.plan()[self.target.pk]["projection"]["occupied"], 1)
        rows = self.plan(later)
        self.assertEqual(rows[self.source.pk]["projection"]["outgoing"], 1)
        self.assertEqual(rows[self.target.pk]["projection"]["incoming"], 0)
        self.assertIsNone(rows[self.target.pk]["projection"]["vacant"])

    def test_forecast_requires_future_date(self):
        self.client.force_authenticate(self.planner)
        for value in (self.today.isoformat(), "invalid"):
            self.assertEqual(self.client.get(self.url, {"project_on": value}).status_code, 400)
