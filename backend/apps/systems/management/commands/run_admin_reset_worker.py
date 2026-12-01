import os
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from ...account_discovery import DiscoveryError
from ...account_reset_dispatch import ResetConnectorClient
from ...account_reset_queue import StagingResetScope
from ...account_reset_worker import run_one_reset


class Command(BaseCommand):
    help = "Process the authorized administrator reset queue for one verified staging deployment."

    def add_arguments(self, parser):
        parser.add_argument("--key-id", required=True)
        parser.add_argument("--mount", default="/connect")
        parser.add_argument("--once", action="store_true", help="Process at most one due reset and exit.")

    def handle(self, *args, **options):
        scope = StagingResetScope.configured()
        if not scope.deployment_id.isascii() or not scope.deployment_id.isdecimal() or int(scope.deployment_id) < 1:
            raise CommandError("Configure the staging queue deployment ID before starting the worker.")
        try:
            client = ResetConnectorClient(
                scope.environment_url, options["mount"], scope.installation_id,
                options["key_id"], os.environ.get("CODVERTS_RESET_STAGING_SECRET", ""),
            )
        except DiscoveryError as error:
            raise CommandError(str(error)) from None
        while True:
            close_old_connections()
            worked = run_one_reset(scope, client)
            if options["once"]:
                self.stdout.write("Checked one reset." if worked else "No resets due.")
                return
            if not worked:
                time.sleep(5)
