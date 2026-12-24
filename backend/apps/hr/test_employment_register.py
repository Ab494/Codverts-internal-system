from django.urls import reverse
from rest_framework.test import APITestCase

from .models import EmploymentApplicationAttempt
from .test_employment_approvals import FlowFixture, operator


class RegisterTests(FlowFixture, APITestCase):
    url = reverse("employment-register")

    def get_register(self, actor, **params):
        self.client.force_authenticate(actor)
        return self.client.get(self.url, params)

    def rows(self, actor, **params):
        response = self.get_register(actor, **params)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("no-store", response["Cache-Control"])
        return response.data["results"]

    def test_private_draft_and_minimal_fields(self):
        self.assertEqual(self.rows(self.viewer), [])
        self.assertEqual(self.rows(self.primary), [])
        self.assertEqual(self.rows(operator("peer", "view_records", "edit_records")), [])
        row, = self.rows(self.author, scope="mine")
        self.assertEqual(row["state"], "draft")
        self.assertEqual(row["approver_name"], "")
        self.assertEqual(set(row), {"review_action", "request_id", "submission_id", "is_owner", "reference", "staff_number", "employee_name", "employee", "kind",
                                    "effective_from", "number", "state", "requester_name", "approver_name"})
        self.assertEqual(row["employee"], self.person.pk)
        self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 405)

    def test_request_page_uses_visible_current_revision_only(self):
        self.assertEqual(self.rows(self.author, request_id=self.pk)[0]["request_id"], self.pk)
        self.assertEqual(self.rows(self.author, request_id=self.pk + 1), [])
        self.assertEqual(self.rows(self.primary, request_id=self.pk), [])
        self.assertEqual(self.get_register(self.author, request_id=0).status_code, 400)
        submission = self.pending()
        self.assertEqual(self.rows(self.primary, request_id=self.pk)[0]["submission_id"], submission)
        self.assertEqual(self.rows(self.subject, request_id=self.pk), [])

    def test_detail_links_are_scoped(self):
        row, = self.rows(self.author)
        self.assertTrue(row["is_owner"])
        self.assertEqual(row["request_id"], self.pk)
        self.assertIsNone(row["submission_id"])
        pk = self.pending()
        row, = self.rows(self.primary)
        self.assertFalse(row["is_owner"])
        self.assertEqual(row["submission_id"], pk)
        self.assertEqual(self.client.get(self.detail).status_code, 403)
        review = reverse("employment-review-detail", args=[pk])
        self.assertEqual(self.client.get(review).status_code, 200)

    def test_review_history_respects_each_assignment(self):
        first = self.pending()
        self.assertEqual(self.decide(first, "returned", comment="Clarify schedule").status_code, 200)
        self.assertEqual(self.revise(3).status_code, 200)
        self.route(self.other)
        result = self.submit(version=4)
        self.assertEqual(result.status_code, 201)
        latest = reverse("employment-review-detail", args=[result.data["id"]])
        old = reverse("employment-review-detail", args=[first])
        self.client.force_authenticate(self.other)
        response = self.client.get(latest)
        self.assertEqual([item["number"] for item in response.data["history"]], [2])
        self.assertNotIn("Clarify schedule", response.content.decode())
        self.client.force_authenticate(self.primary)
        self.assertEqual(self.client.get(latest).status_code, 200)
        self.client.force_authenticate(self.subject)
        self.assertEqual(self.client.get(latest).status_code, 404)
        for actor in (self.viewer, self.author):
            self.client.force_authenticate(actor)
            history = self.client.get(latest).data["history"]
            self.assertEqual([item["number"] for item in history], [2, 1])
            self.assertEqual(history[1]["decision"]["comment"], "Clarify schedule")
            self.assertIsNone(history[0]["decision"])
            self.assertEqual(len(self.client.get(old).data["history"]), 1)

    def test_shared_inbox_and_review_event(self):
        self.route(self.author, self.other)
        submission = self.submit().data["id"]
        self.assertEqual(self.rows(self.author, scope="assigned"), [])
        counts = {"scope": "assigned", "count_only": "1"}
        self.assertEqual(self.get_register(self.viewer, **counts).status_code, 403)
        self.assertEqual(self.get_register(self.author, **counts).data, {"count": 0})
        self.assertEqual(self.get_register(self.other, **counts).data, {"count": 1})
        row, = self.rows(self.other, scope="assigned")
        self.assertEqual(row["submission_id"], submission)
        url = reverse("employment-review-detail", args=[submission])
        response = self.client.get(url)
        event, = response.data["history"]
        self.assertFalse(event["skipped_primary"])
        self.assertTrue(event["is_reviewer"])
        self.assertEqual(event["reviewer"], "Open review")
        self.assertNotIn("@example.test", response.content.decode())
        self.assertNotIn("document_ids", event)
        self.assertEqual(self.decide(submission, "rejected", actor=self.other, comment="Incorrect").status_code, 200)
        self.assertEqual(self.rows(self.other, scope="assigned"), [])
        self.assertEqual(self.client.get(url).data["history"][0]["decision"]["outcome"], "rejected")

    def test_grants(self):
        for actor in (operator("read", "view_records"), operator("only", "view_employment_requests")):
            self.assertEqual(self.get_register(actor).status_code, 403)
        self.assertEqual(self.get_register(self.viewer, scope="assigned").status_code, 403)
        self.author.is_active = False
        self.assertEqual(self.get_register(self.author).status_code, 403)

    def test_latest_revision_does_not_inherit_visibility(self):
        pk = self.pending()
        self.assertEqual(self.rows(self.primary, scope="assigned")[0]["state"], "pending")
        self.assertEqual(self.rows(self.other)[0]["review_action"], "approve")
        self.assertEqual(self.decide(pk, "returned", comment="Review").status_code, 200)
        self.assertEqual(self.rows(self.primary, scope="assigned"), [])
        self.assertEqual(self.rows(self.viewer)[0]["state"], "returned")
        self.assertEqual(self.revise(3).status_code, 200)
        self.assertEqual(self.rows(self.viewer), [])
        self.assertEqual(self.rows(self.primary), [])
        self.assertEqual(self.rows(self.other), [])
        self.assertEqual(self.submit(version=4).status_code, 201)
        row, = self.rows(self.viewer)
        self.assertEqual((row["number"], row["state"]), (2, "pending"))

    def test_filters_and_cancellation(self):
        ref = f"EC-{self.pk:06d}"
        for term in (ref.lower(), "flow-01"):
            row, = self.rows(self.author, search=term, kind="employment_type", state="draft")
            self.assertEqual(row["reference"], ref)
        self.assertEqual(self.rows(self.author, kind="promotion"), [])
        for field in ("kind", "scope", "state"):
            self.assertEqual(self.get_register(self.author, **{field: "bad"}).status_code, 400)
        url = reverse("employment-draft-cancel", args=[self.person.pk, self.pk])
        self.assertEqual(self.post(self.author, url, version=1).status_code, 200)
        self.assertEqual(self.rows(self.author)[0]["state"], "cancelled")

    def test_scheduled_and_latest_attempt(self):
        pk = self.scheduled_submission()
        self.assertEqual(self.decide(pk).status_code, 200)
        self.assertEqual(self.rows(self.viewer, state="scheduled")[0]["state"], "scheduled")
        for result in ("failed", "blocked"):
            EmploymentApplicationAttempt.objects.create(
                submission_id=pk, result=result, source="retry", code="comparison_invalid",
            )
            row, = self.rows(self.viewer)
            self.assertEqual(row["state"], result)

    def test_submit_permission_revocation_limits_owner_to_unsubmitted_drafts(self):
        self.pending()
        self.author.roles.clear()
        editor = operator("editor", "view_records", "edit_records")
        self.author.roles.add(*editor.roles.all())
        self.author.refresh_from_db()
        fresh = type(self.author).objects.get(pk=self.author.pk)
        self.assertEqual(self.rows(fresh), [])

    def test_applied(self):
        self.assertEqual(self.decide(self.pending()).status_code, 200)
        self.assertEqual(self.rows(self.viewer)[0]["state"], "applied")

    def test_revision_cannot_silently_drop_restricted_evidence(self):
        from .models import EmployeeDocument

        doc = EmployeeDocument.objects.create(employee=self.person, category="letter", title="Letter",
                                              file="employee-documents/test", original_name="letter.pdf")
        self.data["document_ids"] = [doc.pk]
        pk = self.create()
        url = reverse("employment-draft-detail", args=[self.person.pk, pk])
        revision = self.client.get(url).data["revisions"][0]
        self.assertEqual(revision["document_ids"], [doc.pk])
        self.assertNotIn("document_titles", revision)
        self.assertNotIn("letter.pdf", str(revision))
        self.author.roles.clear()
        editor = operator("limited", "view_records", "edit_records")
        self.author.roles.add(*editor.roles.all())
        self.client.force_authenticate(type(self.author).objects.get(pk=self.author.pk))
        self.assertEqual(self.client.get(url).data["revisions"][0]["document_ids"], [])
        payload = {**self.data, "document_ids": [], "version": 1}
        self.assertEqual(self.client.put(url, payload, format="json").status_code, 400)
        self.assertEqual(self.client.get(url).data["version"], 1)
