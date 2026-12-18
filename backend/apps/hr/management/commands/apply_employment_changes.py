from django.core.management.base import BaseCommand, CommandError

from apps.hr.employment_application import apply_submission, due_ids
from apps.hr.models import EmploymentSubmission
from apps.hr.services import apply_due_records


class Command(BaseCommand):
    help = "Apply due approvals and synchronize profiles, or retry one unsuccessful submission."

    def add_arguments(self, parser):
        parser.add_argument("--retry-submission", type=int, metavar="ID")

    def handle(self, *args, **options):
        retry = options["retry_submission"]
        if retry is not None and not 0 < retry < 2**63:
            raise CommandError("Invalid submission ID.")
        failures = 0
        for pk in ([retry] if retry is not None else list(due_ids())):
            try:
                attempt = apply_submission(pk, source="retry" if retry is not None else "command")
            except EmploymentSubmission.DoesNotExist:
                raise CommandError("Submission does not exist.") from None
            if not attempt:
                if retry is not None:
                    raise CommandError("Submission is not eligible for retry.")
                continue
            self.stdout.write(f"Submission {pk}: {attempt.result} {attempt.code}".rstrip())
            failures += int(attempt.result != "applied")
        if retry is None:
            count = apply_due_records()
            self.stdout.write(f"Updated employee profiles: {count}")
        if failures:
            raise CommandError(f"Employment changes requiring attention: {failures}")
