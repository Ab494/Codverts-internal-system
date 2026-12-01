import os
from uuid import uuid4

from django.core.management.base import BaseCommand, CommandError

from ...account_discovery import DiscoveryClient, DiscoveryError, parse_origin, sync_accounts
from ...account_reset_dispatch import ResetConnectorClient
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
            client = DiscoveryClient(
                deployment.environment_url, options["mount"], options["installation"], options["key_id"],
                os.environ.get("CODVERTS_DISCOVERY_SECRET", ""),
            )
            if options["reset_key_id"]:
                if "set_admin_password" not in client.capabilities():
                    raise DiscoveryError("The connector does not advertise direct password resets.")
                writer = ResetConnectorClient(
                    deployment.environment_url, options["mount"], options["installation"], options["reset_key_id"],
                    os.environ.get("CODVERTS_ENROLLMENT_RESET_SECRET", ""),
                )
                if client.key_id == writer.key_id or client.secret == writer.secret:
                    raise DiscoveryError("Use distinct discovery and reset credentials.")
                if writer.get_receipt(uuid4()) is not None:
                    raise DiscoveryError("The connector returned a receipt for an unused verification operation ID.")
            count = sync_accounts(deployment, client, check_only=options["check_only"])
        except DiscoveryError as error:
            raise CommandError(str(error)) from None
        if options["check_only"]:
            self.stdout.write(self.style.SUCCESS(f"Verified {count} account records. No enrollment changes saved."))
        else:
            self.stdout.write(self.style.SUCCESS(f"Verified {count} account records."))
