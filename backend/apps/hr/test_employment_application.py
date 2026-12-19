from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, connections, transaction
from django.urls import reverse
from rest_framework.test import APITestCase, APITransactionTestCase

from .employment_application import apply_submission
from .models import EmploymentApplicationAttempt as Attempt, EmploymentReviewHold, Position
from .services import add_employment_record
from .test_employment_approvals import FlowFixture


class ApplicationTests(FlowFixture, APITestCase):
    def command(self, *args):
        out = StringIO()
        call_command("apply_employment_changes", *args, stdout=out)
        return out.getvalue()

    def tomorrow(self):
        return patch("django.utils.timezone.localdate", return_value=self.base.effective_from + timedelta(days=1))

    def test_approval_applies_today_once_and_preserves_unlinked_title(self):
        self.person.job_title = "Legacy"
        self.person.save(update_fields=["job_title"])
        self.pk = self.create()
        pk = self.pending()
        response = self.decide(pk)
        self.assertEqual(response.data["application_status"], "applied")
        self.assertEqual(response.data["outcome"], "approved")
        self.assertIsNone(apply_submission(pk))
        self.assertIsNone(apply_submission(pk, source="retry"))
        attempt = Attempt.objects.get()
        self.assertEqual(attempt.source, "approval")
        self.assertEqual(attempt.record.recorded_by, self.primary)
        self.assertEqual(attempt.record.reason, "contract_change")
        self.assertEqual(attempt.record.note, "")
        self.person.refresh_from_db()
        self.assertEqual(self.person.employment_type, "part_time")
        self.assertEqual(self.person.job_title, "Legacy")
        self.assertEqual(self.person.employment_records.count(), 2)
        self.assertFalse(EmploymentReviewHold.objects.exists())

    def test_scheduled_approval_and_late_worker_preserve_effective_date(self):
        pk = self.scheduled_submission()
        self.assertEqual(self.decide(pk).data["application_status"], "scheduled")
        self.command()
        self.assertIsNone(apply_submission(pk, source="retry"))
        self.assertFalse(Attempt.objects.exists())
        self.assertTrue(EmploymentReviewHold.objects.exists())
        with patch("django.utils.timezone.localdate", return_value=self.base.effective_from + timedelta(days=3)):
            self.assertIn(f"Submission {pk}: applied", self.command())
            self.command()
            result = self.client.get(reverse("employment-review-detail", args=[pk]))
            self.assertEqual(result.data["state"], "approved")
            self.assertEqual(result.data["application_status"], "applied")
        attempt = Attempt.objects.get()
        self.assertEqual(attempt.record.effective_from, self.base.effective_from + timedelta(days=1))
        self.assertEqual(self.person.employment_records.count(), 2)
        self.assertFalse(EmploymentReviewHold.objects.exists())

    def test_known_later_record_still_wins_when_worker_is_late(self):
        later = add_employment_record(
            self.person, effective_from=self.base.effective_from + timedelta(days=2),
            reason="correction", employment_type="full_time",
        )
        pk = self.scheduled_submission()
        self.assertEqual(self.decide(pk).status_code, 200)
        with patch("django.utils.timezone.localdate", return_value=later.effective_from):
            self.command()
        self.person.refresh_from_db()
        self.assertEqual(self.person.employment_type, "full_time")
        self.assertEqual(self.person.employment_records.first(), later)
        self.assertEqual(Attempt.objects.get().record.employment_type, "part_time")

    def test_pending_and_rejected_never_execute(self):
        pk = self.pending()
        self.assertIsNone(apply_submission(pk))
        self.assertEqual(self.decide(pk, "rejected", comment="Declined").status_code, 200)
        self.assertIsNone(apply_submission(pk))
        self.assertFalse(Attempt.objects.exists())
        self.assertEqual(self.person.employment_records.get(), self.base)

    def test_stale_comparison_retains_hold_and_retry_revalidates(self):
        pk = self.scheduled_submission()
        self.assertEqual(self.decide(pk).status_code, 200)
        add_employment_record(self.person, effective_from=self.base.effective_from, reason="correction")
        with self.tomorrow():
            with self.assertRaises(CommandError):
                self.command()
            self.command()
            self.assertEqual(Attempt.objects.get().code, "comparison_invalid")
            with self.assertRaises(CommandError):
                self.command("--retry-submission", str(pk))
        self.assertEqual(Attempt.objects.filter(result="blocked").count(), 2)
        self.assertTrue(EmploymentReviewHold.objects.exists())
        self.assertEqual(self.person.employment_records.count(), 2)

    def test_disabled_reviewer_blocks_due_execution(self):
        pk = self.scheduled_submission()
        self.assertEqual(self.decide(pk).status_code, 200)
        self.primary.is_active = False
        self.primary.save(update_fields=["is_active"])
        with self.tomorrow():
            self.assertEqual(apply_submission(pk).code, "reviewer_ineligible")
        self.assertTrue(EmploymentReviewHold.objects.exists())
        self.assertEqual(self.person.employment_records.get(), self.base)

    def test_missing_hold_does_not_authorize_execution(self):
        pk = self.scheduled_submission()
        self.assertEqual(self.decide(pk).status_code, 200)
        EmploymentReviewHold.objects.all().delete()
        with self.tomorrow():
            self.assertEqual(apply_submission(pk).code, "review_changed")
        self.assertEqual(self.person.employment_records.get(), self.base)

    def test_write_failure_rolls_back_and_targeted_retry_succeeds(self):
        pk = self.pending()

        def fail_after_write(*args, **kwargs):
            add_employment_record(*args, **kwargs)
            raise IntegrityError("private database detail")

        with patch("apps.hr.employment_application.add_employment_record", side_effect=fail_after_write):
            result = self.decide(pk)
        self.assertEqual(result.data["application_status"], "failed")
        self.assertNotIn("private database detail", str(result.data))
        self.person.refresh_from_db()
        self.assertEqual(self.person.employment_type, "full_time")
        self.assertEqual(self.person.employment_records.get(), self.base)
        self.assertTrue(EmploymentReviewHold.objects.exists())
        self.command()
        self.assertEqual(Attempt.objects.get().code, "database_error")
        self.command("--retry-submission", str(pk))
        self.assertEqual(Attempt.objects.get(result="applied").source, "retry")
        self.assertFalse(EmploymentReviewHold.objects.exists())
        self.person.refresh_from_db()
        self.assertEqual(self.person.employment_type, "part_time")
        with self.assertRaises(CommandError):
            self.command("--retry-submission", str(pk))

    def test_position_assignment_and_unique_success_constraint(self):
        position = Position.objects.create(title="Analyst")
        self.data["kind"] = "position"
        self.data["proposal"].pop("employment_type")
        self.data["proposal"]["position"] = position.pk
        self.pk = self.create()
        pk = self.pending()
        self.assertEqual(self.decide(pk).data["application_status"], "applied")
        self.person.refresh_from_db()
        self.assertEqual(self.person.job_title, "Analyst")
        self.assertEqual(Attempt.objects.get().record.reason, "position")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Attempt.objects.create(submission_id=pk, record=self.base, result="applied", source="command")


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locking")
class ApplicationRaceTests(FlowFixture, APITransactionTestCase):
    def test_two_workers_append_only_once(self):
        pk = self.scheduled_submission()
        self.assertEqual(self.decide(pk).status_code, 200)
        barrier = Barrier(2)

        def run():
            try:
                barrier.wait(timeout=10)
                return apply_submission(pk) is not None
            finally:
                connections.close_all()

        with patch("django.utils.timezone.localdate", return_value=self.base.effective_from + timedelta(days=1)):
            with ThreadPoolExecutor(max_workers=2) as pool:
                jobs = [pool.submit(run) for _ in range(2)]
                self.assertEqual(sum(job.result(timeout=20) for job in jobs), 1)
        self.assertEqual(Attempt.objects.get().result, "applied")
        self.assertEqual(self.person.employment_records.count(), 2)
        self.assertFalse(EmploymentReviewHold.objects.exists())
