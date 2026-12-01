import os

from django.core.management.base import BaseCommand, CommandError

from ...account_discovery import DiscoveryError, parse_origin
from ...account_enrollment import enroll_deployment
from ...models import Deployment


class Command(BaseCommand):
    help = "Enroll or refresh an existing deployment through its verified HTTPS connector."

    def add_arguments(self, parser):
        parser.add_argument("deployment", type=int)
        parser.add_argument("--origin", required=True, help="Explicitly approved connector HTTPS origin.")
        parser.add_argument("--installation", required=True)
        parser.add_argument("--key-id", required=True)
        parser.add_argument("--mount", default="/connect")
        parser.add_argument("--check-only", action="store_true", help="Verify discovery without saving account records.")
        parser.add_argument("--reset-key-id", help="Also require direct password reset support and verify the write credential.")

    def handle(self, *args, **options):
        deployment = Deployment.objects.filter(pk=options["deployment"], status=Deployment.Status.ACTIVE).first()
        if deployment is None:
            raise CommandError("Choose an active deployment.")
        try:
            if parse_origin(options["origin"]) != parse_origin(deployment.environment_url):
                raise DiscoveryError("The approved connector origin differs from the deployment record.")
            count = enroll_deployment(
                deployment, installation=options["installation"], key_id=options["key_id"], mount=options["mount"],
                secret=os.environ.get("CODVERTS_DISCOVERY_SECRET", ""),
                reset_key_id=options["reset_key_id"], reset_secret=os.environ.get("CODVERTS_ENROLLMENT_RESET_SECRET"),
                check_only=options["check_only"],
            )
        except DiscoveryError as error:
            raise CommandError(str(error)) from None
        if options["check_only"]:
            self.stdout.write(self.style.SUCCESS(f"Verified {count} account records. No enrollment changes saved."))
        else:
            self.stdout.write(self.style.SUCCESS(f"Verified {count} account records."))
