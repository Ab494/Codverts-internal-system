import os

from django.core.management.base import BaseCommand, CommandError

from ...account_discovery import DiscoveryClient, DiscoveryError, parse_origin, sync_accounts
from ...models import Deployment


class Command(BaseCommand):
    help = "Import verified account metadata from an active deployment's HTTPS connector."

    def add_arguments(self, parser):
        parser.add_argument("deployment", type=int)
        parser.add_argument("--origin", required=True, help="Explicitly approved connector HTTPS origin.")
        parser.add_argument("--installation", required=True)
        parser.add_argument("--key-id", required=True)
        parser.add_argument("--mount", default="/connect")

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
            count = sync_accounts(deployment, client)
        except DiscoveryError as error:
            raise CommandError(str(error)) from None
        self.stdout.write(self.style.SUCCESS(f"Verified {count} account records."))
