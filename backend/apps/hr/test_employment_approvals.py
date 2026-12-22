from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.db import connection, connections
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import EmployeeProfile

from .models import (
    EmployeeDocument, EmploymentApprovalRoute, EmploymentChangeRequest, EmploymentDecision,
    EmploymentReviewHold, EmploymentSubmission,
)
from .services import add_employment_record


def operator(name, *codes):
    user = User.objects.create(email=f"flow-{name}@example.test")
    role = Role.objects.create(name=f"Flow {name}")
    for code in codes:
        RolePermission.objects.create(role=role, code=f"people.{code}")
    user.roles.add(role)
    return user


class FlowFixture:
    def setUp(self):
        super().setUp()
        self.config = operator("config", "manage_approval_flows")
        self.author = operator("author", "view_records", "edit_records", "submit_employment_changes",
                               "approve_employment_changes", "view_documents")
        self.primary = operator("primary", "view_records", "approve_employment_changes")
        self.other = operator("other", "view_records", "approve_employment_changes")
        self.viewer = operator("viewer", "view_records", "view_employment_requests")
        self.subject = operator("subject", "view_records", "approve_employment_changes")
        self.person = EmployeeProfile.objects.create(user=self.subject, employee_id="FLOW-01")
        self.base = add_employment_record(self.person, effective_from=timezone.localdate(), reason="hired")
        self.data = {
            "kind": "employment_type", "justification": "Schedule change", "document_ids": [],
            "proposal": {"effective_from": self.base.effective_from.isoformat(),
                         "base_record_id": self.base.pk, "employment_type": "part_time"},
        }
        self.route_url = reverse("employment-approval-route")
        self.drafts = reverse("employment-draft-list", args=[self.person.pk])
        self.pk = self.create()
        self.detail = reverse("employment-draft-detail", args=[self.person.pk, self.pk])

    def post(self, actor, url, **payload):
        self.client.force_authenticate(actor)
        return self.client.post(url, payload, format="json")

    def create(self):
        result = self.post(self.author, self.drafts, **self.data)
        self.assertEqual(result.status_code, 201, result.data)
        return result.data["id"]

    def route(self, primary=None, alternate=None):
        response = self.post(self.config, self.route_url, primary=(primary or self.primary).pk,
                             alternate=alternate.pk if alternate else None)
        self.assertEqual(response.status_code, 201, response.data)

    def submit(self, version=1, pk=None, **extra):
        url = reverse("employment-draft-submit", args=[self.person.pk, pk or self.pk])
        return self.post(self.author, url, version=version, **extra)

    def scheduled_submission(self):
        self.data["proposal"]["effective_from"] = (self.base.effective_from + timedelta(days=1)).isoformat()
        self.pk = self.create()
        return self.pending()

    def pending(self):
        self.route()
        response = self.submit()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["version"], 2)
        return response.data["id"]

    def decide(self, submission, outcome="approved", actor=None, version=2, comment=""):
        return self.post(actor or self.primary, reverse("employment-review-decide", args=[submission]),
                         version=version, outcome=outcome, comment=comment)

    def revise(self, version):
        self.client.force_authenticate(self.author)
        return self.client.put(self.detail, {**self.data, "version": version}, format="json")


class EmploymentApprovalTests(FlowFixture, APITestCase):
    def test_route_settings_private_and_eligible_only(self):
        url = self.route_url + "?settings=1"
        self.client.force_authenticate(self.viewer)
        self.assertEqual(self.client.get(url).status_code, 403)
        missing = operator("missing", "approve_employment_changes")
        self.other.is_active = False
        self.other.save(update_fields=["is_active"])
        self.client.force_authenticate(self.config)
        result = self.client.get(url)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["history"], [])
        ids = {person["id"] for person in result.data["candidates"]}
        self.assertIn(self.primary.pk, ids)
        self.assertTrue(ids.isdisjoint({self.other.pk, missing.pk, self.viewer.pk}))
        self.assertNotIn("@example.test", result.content.decode())
        self.assertIn("no-store", result["Cache-Control"])
        self.assertEqual(self.client.get(self.route_url).status_code, 204)

    def test_route_version_and_existing_reviewer(self):
        def save(expected, primary):
            return self.post(self.config, self.route_url, primary=primary.pk, alternate=None,
                             expected_route=expected)

        first = save(0, self.primary)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(save(0, self.other).status_code, 409)
        self.assertEqual(save(first.data["id"], self.primary).status_code, 400)
        second = save(first.data["id"], self.other)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(save(first.data["id"], self.primary).status_code, 409)
        history = self.client.get(self.route_url + "?settings=1").data["history"]
        self.assertEqual([entry["id"] for entry in history], [second.data["id"], first.data["id"]])
        self.assertEqual(history[0]["configured_by"]["id"], self.config.pk)
        submission = EmploymentSubmission.objects.get()
        self.assertEqual(submission.route_id, first.data["id"])
        self.assertEqual(submission.approver_id, self.primary.pk)

    def test_no_route_or_spoofed_reviewer(self):
        self.assertEqual(self.submit().status_code, 409)
        self.assertEqual(self.submit(approver=self.author.pk).status_code, 400)
        self.assertFalse(EmploymentSubmission.objects.exists())
        self.assertEqual(EmploymentChangeRequest.objects.get().version, 1)

    def test_configuration_permissions_and_invalid_assignments(self):
        for user, primary, alternate, expected in (
            (self.author, self.primary, None, 403), (self.config, self.viewer, None, 400),
            (self.config, self.primary, self.primary.pk, 400),
        ):
            response = self.post(user, self.route_url, primary=primary.pk, alternate=alternate)
            self.assertEqual(response.status_code, expected)
        self.assertFalse(EmploymentApprovalRoute.objects.exists())

    def test_self_review_blocked_and_alternate_recorded(self):
        self.route(self.author)
        self.assertEqual(self.submit().status_code, 409)
        self.route(self.subject, self.author)
        self.assertEqual(self.submit().status_code, 409)
        self.route(self.author, self.other)
        response = self.submit()
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["skipped_primary"])
        self.assertEqual(response.data["approver"], self.other.pk)
        self.assertEqual(self.decide(response.data["id"], actor=self.author).status_code, 404)

    def test_only_assigned_reviewer_can_decide_even_after_route_change(self):
        pk = self.scheduled_submission()
        self.route(self.other)
        self.assertEqual(self.decide(pk, actor=self.other).status_code, 404)
        self.assertEqual(self.decide(pk, actor=self.viewer).status_code, 403)
        self.assertEqual(self.decide(pk, version=1).status_code, 409)
        self.assertEqual(self.decide(pk).status_code, 200)
        self.assertEqual(self.decide(pk, version=3).status_code, 409)
        self.assertEqual(EmploymentDecision.objects.get().actor, self.primary)
        self.assertEqual(self.person.employment_records.get(), self.base)
        self.person.refresh_from_db()
        self.assertEqual(self.person.employment_type, "full_time")
        self.assertEqual(self.submit(pk=self.create()).status_code, 409)

    def test_pending_blocks_revision_cancellation_and_competing_submission(self):
        self.pending()
        self.assertEqual(self.revise(2).status_code, 409)
        url = reverse("employment-draft-cancel", args=[self.person.pk, self.pk])
        self.assertEqual(self.post(self.author, url, version=2).status_code, 409)
        self.assertEqual(self.submit(pk=self.create()).status_code, 409)
        self.assertEqual(EmploymentReviewHold.objects.count(), 1)

    def test_return_requires_feedback_and_new_revision(self):
        pk = self.pending()
        self.assertEqual(self.decide(pk, "returned", comment="   ").status_code, 400)
        self.assertEqual(self.decide(pk, "returned", comment="Check date").status_code, 200)
        self.assertEqual(self.submit(version=3).status_code, 409)
        self.assertEqual(self.revise(3).status_code, 200)
        self.assertEqual(self.submit(version=4).status_code, 201)
        self.assertEqual(EmploymentSubmission.objects.count(), 2)
        self.assertEqual(EmploymentDecision.objects.get().comment, "Check date")
        self.assertEqual(self.decide(pk, version=5).status_code, 409)
        self.assertEqual(list(EmploymentChangeRequest.objects.get().revisions.values_list("number", flat=True)), [2, 1])

    def test_rejection_is_terminal_and_releases_hold(self):
        pk = self.pending()
        self.assertEqual(self.decide(pk, "rejected").status_code, 400)
        self.assertEqual(self.decide(pk, "rejected", comment="Role unavailable").status_code, 200)
        self.assertEqual(self.revise(3).status_code, 409)
        self.assertFalse(EmploymentReviewHold.objects.exists())
        self.assertEqual(self.submit(pk=self.create()).status_code, 201)

    def test_requester_withdrawal(self):
        pk = self.pending()
        url = reverse("employment-review-withdraw", args=[pk])
        self.assertEqual(self.post(self.other, url, version=2).status_code, 403)
        self.assertEqual(self.post(self.author, url, version=2).status_code, 200)
        self.assertEqual(self.decide(pk, version=3).status_code, 409)
        self.assertEqual(self.revise(3).status_code, 200)
        self.assertEqual(self.submit(version=4).status_code, 201)

    def test_scoped_review_and_feedback_visibility(self):
        pk = self.pending()
        url = reverse("employment-review-detail", args=[pk])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(reverse("employment-review-list")).data["count"], 0)
        for user in (self.primary, self.viewer, self.author):
            self.client.force_authenticate(user)
            result = self.client.get(url)
            self.assertEqual(result.status_code, 200)
            self.assertIn("no-store", result["Cache-Control"])
            self.assertEqual(result.data["state"], "pending")
            self.assertIsNone(result.data["decision"])
        self.assertEqual(self.decide(pk, "returned", comment="Review evidence").status_code, 200)
        self.client.force_authenticate(self.author)
        self.assertEqual(self.client.get(url).data["decision"]["comment"], "Review evidence")
        self.assertEqual(self.client.get(self.detail).data["workflow_status"], "returned")

    def test_stale_employment_blocks_approval(self):
        pk = self.pending()
        add_employment_record(self.person, effective_from=self.base.effective_from, reason="correction")
        self.assertEqual(self.decide(pk).status_code, 400)
        self.assertFalse(EmploymentDecision.objects.exists())

    def test_permissions_rechecked(self):
        pk = self.pending()
        RolePermission.objects.filter(role__users=self.primary, code="people.approve_employment_changes").delete()
        self.assertEqual(self.decide(pk, actor=User.objects.get(pk=self.primary.pk)).status_code, 403)
        self.assertFalse(EmploymentDecision.objects.exists())

    def test_no_submission_permission(self):
        self.route()
        RolePermission.objects.filter(role__users=self.author, code="people.submit_employment_changes").delete()
        self.author = User.objects.get(pk=self.author.pk)
        self.assertEqual(self.submit().status_code, 403)

    def test_evidence_without_category_access_cannot_be_approved(self):
        doc = EmployeeDocument.objects.create(employee=self.person, category="letter", title="Private letter",
                                              file="employee-documents/fixture", original_name="fixture.pdf")
        self.data["document_ids"] = [doc.pk]
        self.pk = self.create()
        pk = self.pending()
        self.client.force_authenticate(self.primary)
        result = self.client.get(reverse("employment-review-detail", args=[pk]))
        self.assertEqual(result.data["revision"]["document_ids"], [])
        self.assertNotIn("document_titles", result.data["revision"])
        self.assertEqual(self.decide(pk).status_code, 403)
        self.assertFalse(EmploymentDecision.objects.exists())

    def test_failed_reservation_rolls_back_submission(self):
        self.route()
        with patch.object(EmploymentReviewHold.objects, "create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.submit()
        self.assertFalse(EmploymentSubmission.objects.exists())
        self.assertEqual(EmploymentChangeRequest.objects.get().version, 1)


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locking")
class EmploymentDecisionRaceTests(FlowFixture, APITransactionTestCase):
    def test_decision_racing_with_withdrawal_has_one_winner(self):
        pk = self.scheduled_submission()
        barrier = Barrier(2)

        def run(action):
            try:
                client = APIClient()
                actor = self.author if action == "withdraw" else self.primary
                client.force_authenticate(User.objects.get(pk=actor.pk))
                url = reverse(f"employment-review-{action}", args=[pk])
                data = {"version": 2}
                if action == "decide":
                    data["outcome"] = "approved"
                barrier.wait(timeout=10)
                return client.post(url, data, format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(run, ("decide", "withdraw"))), [200, 409])
        decision = EmploymentDecision.objects.get()
        self.assertEqual(EmploymentReviewHold.objects.exists(), decision.outcome == "approved")
        self.assertEqual(EmploymentChangeRequest.objects.get(pk=self.pk).version, 3)
