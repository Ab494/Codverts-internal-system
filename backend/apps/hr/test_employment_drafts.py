from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import EmployeeProfile

from .models import (
    EmployeeDocument, EmploymentChangeEvidence, EmploymentChangeRequest, EmploymentChangeRevision,
)
from .services import add_employment_record


class EmploymentDraftTests(APITestCase):
    @staticmethod
    def operator(name, *codes):
        user = User.objects.create(email=f"{name}@example.test")
        role = Role.objects.create(name=f"Draft {name}")
        for code in codes:
            RolePermission.objects.create(role=role, code=f"people.{code}")
        user.roles.add(role)
        return user

    @classmethod
    def setUpTestData(cls):
        cls.editor = cls.operator("editor", "view_records", "edit_records", "view_documents")
        cls.second = cls.operator("second", "view_records", "edit_records")
        cls.reader = cls.operator("reader", "view_records")
        cls.blind = cls.operator("blind", "edit_records")
        cls.today = timezone.localdate()
        cls.person = EmployeeProfile.objects.create(user=cls.reader, employee_id="DR-01", job_title="Legacy title")
        cls.manager = EmployeeProfile.objects.create(user=cls.blind, employee_id="DR-02")
        add_employment_record(cls.manager, effective_from=cls.today, reason="hired")
        cls.base = add_employment_record(
            cls.person, effective_from=cls.today, reason="hired", supervisor=cls.manager.user,
        )
        cls.url = reverse("employment-draft-list", args=[cls.person.pk])
        cls.payload = {
            "kind": "employment_type", "justification": "Agreed working pattern", "document_ids": [],
            "proposal": {"base_record_id": cls.base.pk, "effective_from": cls.today.isoformat(),
                         "employment_type": "part_time"},
        }

    def setUp(self):
        self.client.force_authenticate(self.editor)

    def create(self, **changes):
        result = self.client.post(self.url, {**self.payload, **changes}, format="json")
        self.assertEqual(result.status_code, 201, result.data)
        self.pk = result.data["id"]
        self.detail = reverse("employment-draft-detail", args=[self.person.pk, self.pk])
        self.cancel = reverse("employment-draft-cancel", args=[self.person.pk, self.pk])
        return result.data

    def revise(self, version=1, **changes):
        return self.client.put(self.detail, {**self.payload, "version": version, **changes}, format="json")

    def document(self, employee, category="letter"):
        return EmployeeDocument.objects.create(
            employee=employee, category=category, title="Confidential fixture",
            file="employee-documents/fixture", original_name="fixture.pdf",
        )

    def test_create_freezes_comparison_without_changing_employment(self):
        data = self.create()
        self.assertEqual(data["status"], "draft")
        self.assertEqual(data["reference"], f"EC-{self.pk:06d}")
        self.assertEqual(data["requester"], self.editor.pk)
        result = self.client.get(self.detail)
        self.assertEqual(result.status_code, 200)
        self.assertIn("no-store", result["Cache-Control"])
        row, = result.data["revisions"]
        self.assertEqual(row["comparison"]["before"]["job_title"], "Legacy title")
        self.assertEqual(row["comparison"]["after"]["employment_type"], "part_time")
        self.assertEqual(row["comparison"]["after"]["supervisor"], self.manager.user_id)
        self.assertNotIn("supervisor", row["proposal"])
        self.person.refresh_from_db()
        self.assertEqual(self.person.employment_type, "full_time")
        self.assertEqual(self.person.employment_records.get(), self.base)

    def test_revisions_preserve_previous_justification_and_explicit_null(self):
        self.create()
        response = self.revise(
            kind="supervisor", justification="Reporting line review",
            proposal={"base_record_id": self.base.pk, "effective_from": self.today.isoformat(), "supervisor": None},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["version"], 2)
        latest, original = self.client.get(self.detail).data["revisions"]
        self.assertIsNone(latest["proposal"]["supervisor"])
        self.assertEqual(original["justification"], self.payload["justification"])
        self.assertEqual(self.revise().status_code, 409)
        self.assertEqual(self.client.post(self.cancel, {"version": 1}, format="json").status_code, 409)
        self.assertEqual(EmploymentChangeRevision.objects.count(), 2)

    def test_cancel_is_terminal_and_preserves_history(self):
        self.create()
        response = self.client.post(self.cancel, {"version": 1}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "cancelled")
        self.assertTrue(response.data["cancelled_at"])
        self.assertEqual(self.revise(version=2).status_code, 409)
        self.assertEqual(self.client.post(self.cancel, {"version": 2}, format="json").status_code, 409)
        self.assertEqual(self.client.delete(self.detail).status_code, 405)
        self.assertEqual(EmploymentChangeRevision.objects.count(), 1)
        self.assertEqual(self.person.employment_records.get(), self.base)

    def test_other_editor_cannot_read_revise_or_cancel(self):
        self.create()
        wrong = reverse("employment-draft-detail", args=[self.manager.pk, self.pk])
        self.assertEqual(self.client.get(wrong).status_code, 404)
        self.client.force_authenticate(self.second)
        self.assertEqual(self.client.get(self.url).data["count"], 0)
        self.assertEqual(self.client.get(self.detail).status_code, 404)
        self.assertEqual(self.revise().status_code, 404)
        self.assertEqual(self.client.post(self.cancel, {"version": 1}, format="json").status_code, 404)

    def test_rechecks_permissions(self):
        self.create()
        self.editor.is_active = False
        for user in (self.reader, self.blind, self.editor):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.post(self.url, self.payload, format="json").status_code, 403)
            self.assertEqual(self.client.get(self.detail).status_code, 403)
            self.assertEqual(self.revise().status_code, 403)
            self.assertEqual(self.client.post(self.cancel, {"version": 1}, format="json").status_code, 403)

    def test_blocks_spoofing_mismatched_kind_and_missing_baseline(self):
        for changes in (
            {"requester": self.second.pk}, {"status": "approved"}, {"employee": self.manager.pk},
            {"kind": "promotion"}, {"justification": "  "}, {"comparison": {}},
            {"proposal": {"effective_from": self.today.isoformat(), "employment_type": "intern"}},
        ):
            result = self.client.post(self.url, {**self.payload, **changes}, format="json")
            self.assertEqual(result.status_code, 400)
        self.assertFalse(EmploymentChangeRequest.objects.exists())

    def test_recheck_after_intervening_employment_change(self):
        self.create()
        add_employment_record(self.person, effective_from=self.today, reason="correction", employment_type="intern")
        self.assertEqual(self.revise().status_code, 400)
        self.assertEqual(EmploymentChangeRequest.objects.get().version, 1)
        row = EmploymentChangeRevision.objects.get()
        self.assertEqual(row.comparison["before"]["employment_type"], "full_time")

    def test_documents_scoped_by_employee_and_category(self):
        letter = self.document(self.person)
        contract = self.document(self.person, "contract")
        unrelated = self.document(self.manager)
        for ids in ([contract.pk], [unrelated.pk], [letter.pk, letter.pk]):
            result = self.client.post(self.url, {**self.payload, "document_ids": ids}, format="json")
            self.assertEqual(result.status_code, 400)
        self.create(document_ids=[letter.pk])
        response = self.client.get(self.detail)
        self.assertEqual(response.data["revisions"][0]["document_ids"], [letter.pk])
        self.assertNotIn("fixture", response.content.decode())
        RolePermission.objects.filter(role__users=self.editor, code="people.view_documents").delete()
        self.client.force_authenticate(User.objects.get(pk=self.editor.pk))
        self.assertEqual(self.client.get(self.detail).data["revisions"][0]["document_ids"], [])
        self.assertEqual(self.revise(document_ids=[letter.pk]).status_code, 400)

    def test_evidence_failure_rolls_back_header_and_revision(self):
        letter = self.document(self.person)
        with patch.object(EmploymentChangeEvidence.objects, "bulk_create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.client.post(self.url, {**self.payload, "document_ids": [letter.pk]}, format="json")
        self.assertFalse(EmploymentChangeRequest.objects.exists())
        self.assertFalse(EmploymentChangeRevision.objects.exists())
