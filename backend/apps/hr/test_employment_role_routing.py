from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless

from django.db import connection, connections
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase

from apps.accounts.models import RolePermission, User

from .models import EmploymentApprovalRoute, EmploymentDecision, EmploymentSubmission
from .position_capacity import planned_moves
from .test_employment_approvals import FlowFixture


class RoleRoutingTests(FlowFixture, APITestCase):
    def setUp(self):
        super().setUp()
        self.role = self.primary.roles.get()
        self.other.roles.add(self.role)
        self.author.roles.add(self.role)
        self.subject.roles.add(self.role)

    def shared(self):
        result = self.submit()
        self.assertEqual(result.status_code, 201, result.data)
        self.assertIsNone(result.data["approver"])
        return result.data["id"]

    def inbox(self, user):
        self.client.force_authenticate(user)
        return self.client.get(reverse("employment-register"), {"scope": "assigned"}).data

    def override(self, user, pk, reason="Independent review unavailable", **extra):
        payload = {"version": 2, "comment": reason, "outcome": "approved", **extra}
        return self.post(user, reverse("employment-review-override", args=[pk]), **payload)

    def admin(self):
        User.objects.filter(pk=self.author.pk).update(is_superuser=True)
        return User.objects.get(pk=self.author.pk)

    def test_shared_inbox_and_first_decision(self):
        pk = self.shared()
        for member in (self.primary, self.other):
            row, = self.inbox(member)["results"]
            self.assertEqual(row["review_action"], "approve")
        for excluded in (self.subject, self.author):
            self.assertEqual(self.inbox(excluded)["count"], 0)
            self.assertEqual(self.decide(pk, actor=excluded).status_code, 404)
        result = self.decide(pk, actor=self.other)
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["application_status"], "applied")
        self.assertFalse(result.data["admin_override"])
        self.assertEqual(self.inbox(self.primary)["count"], 0)
        self.assertIn(self.decide(pk).status_code, (404, 409))
        self.assertEqual(EmploymentDecision.objects.get().actor_id, self.other.pk)

    def test_removing_one_role_keeps_other_grants(self):
        pk = self.shared()
        self.other.roles.remove(self.role)
        self.assertEqual(self.inbox(self.other)["count"], 1)
        self.assertEqual(self.decide(pk, actor=self.other).status_code, 200)

    def test_permission_revocation_removes_inbox_and_access(self):
        pk = self.shared()
        self.other.roles.clear()
        fresh = User.objects.get(pk=self.other.pk)
        self.client.force_authenticate(fresh)
        self.assertEqual(self.client.get(reverse("employment-register")).status_code, 403)
        self.assertEqual(self.decide(pk, actor=fresh).status_code, 403)
        self.assertFalse(EmploymentDecision.objects.exists())

    def test_legacy_pending_shared_and_original_reviewer_preserved(self):
        pk = self.pending()
        original = EmploymentApprovalRoute.objects.get()
        EmploymentSubmission.objects.filter(pk=pk).update(route=original, approver=self.primary)
        self.assertEqual(self.inbox(self.other)["count"], 1)
        self.assertEqual(self.decide(pk, actor=self.other).data["application_status"], "applied")
        decision = EmploymentDecision.objects.get()
        self.assertTrue(decision.permission_review)
        self.assertEqual(decision.submission.approver_id, self.primary.pk)
        self.assertEqual(decision.actor_id, self.other.pk)

    def test_override_is_explicit_and_audited(self):
        pk = self.pending()
        self.assertEqual(self.override(self.primary, pk).status_code, 403)
        admin = self.admin()
        self.assertEqual(self.override(admin, pk, "  ").status_code, 400)
        self.assertEqual(self.override(admin, pk, version=1).status_code, 409)
        self.assertEqual(self.decide(pk, actor=admin).status_code, 404)
        result = self.override(admin, pk)
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["application_status"], "applied")
        decision = EmploymentDecision.objects.get()
        self.assertTrue(decision.admin_override)
        self.assertEqual(decision.actor_id, admin.pk)
        self.assertEqual(decision.comment, "Independent review unavailable")
        self.assertIsNone(decision.submission.approver_id)
        self.assertEqual(self.override(admin, pk).status_code, 409)

    def test_new_route_preserves_named_submission(self):
        pk = self.pending()
        previous = EmploymentApprovalRoute.objects.get()
        EmploymentSubmission.objects.filter(pk=pk).update(route=previous, approver=self.primary)
        self.assertEqual(self.inbox(self.other)["count"], 1)
        self.assertEqual(EmploymentSubmission.objects.get(pk=pk).route_id, previous.pk)
        self.assertEqual(self.override(self.admin(), pk, outcome="returned").status_code, 200)
        self.assertEqual(self.revise(3).status_code, 200)
        self.assertEqual(self.submit(version=4).status_code, 201)
        self.assertEqual(self.inbox(self.other)["count"], 1)

    def test_future_role_decision_rechecks_role_grant(self):
        self.data["proposal"]["effective_from"] = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.pk = self.create()
        pk = self.shared()
        self.assertEqual(self.decide(pk, actor=self.other).data["application_status"], "scheduled")
        self.assertEqual(len(planned_moves(timezone.localdate())), 1)
        RolePermission.objects.filter(role__users=self.other, code="people.approve_employment_changes").delete()
        self.assertEqual(planned_moves(timezone.localdate()), [])

    def test_override_is_recorded_in_visible_history(self):
        pk = self.shared()
        admin = self.admin()
        url = reverse("employment-review-detail", args=[pk])
        self.client.force_authenticate(self.primary)
        self.assertFalse(self.client.get(url).data["can_override"])
        self.client.force_authenticate(admin)
        self.assertTrue(self.client.get(url).data["can_override"])
        self.assertEqual(self.override(admin, pk, outcome="rejected").status_code, 200)
        detail = self.client.get(url).data
        self.assertFalse(detail["can_override"])
        event, = detail["history"]
        self.assertTrue(event["decision"]["admin_override"])
        self.assertEqual(event["decision"]["actor"], admin.pk)
        self.assertEqual(event["reviewer"], "Open review")

    def test_override_forecast_requires_active_admin(self):
        pk = self.scheduled_submission()
        admin = self.admin()
        self.assertEqual(self.override(admin, pk).data["application_status"], "scheduled")
        self.assertEqual(len(planned_moves(timezone.localdate())), 1)
        User.objects.filter(pk=admin.pk).update(is_superuser=False)
        self.assertEqual(planned_moves(timezone.localdate()), [])


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locking")
class RoleRaceTests(FlowFixture, APITransactionTestCase):
    def test_two_role_reviewers_have_one_winner(self):
        role = self.primary.roles.get()
        self.other.roles.add(role)
        pk = self.submit().data["id"]
        barrier = Barrier(2)

        def review(user_id):
            try:
                client = APIClient()
                client.force_authenticate(User.objects.get(pk=user_id))
                url = reverse("employment-review-decide", args=[pk])
                barrier.wait(timeout=10)
                return client.post(url, {"version": 2, "outcome": "returned",
                                         "comment": "Check dates"}, format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = sorted(pool.map(review, [self.primary.pk, self.other.pk]))
        self.assertEqual(results[0], 200)
        self.assertIn(results[1], (404, 409))
        self.assertEqual(EmploymentDecision.objects.count(), 1)


class RowActionTests(FlowFixture, APITestCase):
    def test_grants_and_override_are_distinct(self):
        self.pending()
        for actor, label in ((self.viewer, ""), (self.author, ""), (self.other, "approve")):
            self.client.force_authenticate(actor)
            row, = self.client.get(reverse("employment-register")).data["results"]
            self.assertEqual(row["review_action"], label)
        User.objects.filter(pk=self.author.pk).update(is_superuser=True)
        self.client.force_authenticate(User.objects.get(pk=self.author.pk))
        row, = self.client.get(reverse("employment-register")).data["results"]
        self.assertEqual(row["review_action"], "override")
