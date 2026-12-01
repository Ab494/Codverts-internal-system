import os
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.utils import timezone

from ...account_discovery import DiscoveryError
from ...account_management_models import AdminResetDispatch
from ...account_reset_config import configured_reset_deployments
from ...account_reset_dispatch import ResetConnectorClient
from ...account_reset_queue import StagingResetScope
from ...account_reset_worker import run_one_reset


class Command(BaseCommand):
    help = "Reconcile authorized administrator resets for configured deployments."

    def add_arguments(self, parser):
        parser.add_argument("--key-id", help="Write key ID for the legacy single-deployment configuration.")
        parser.add_argument("--mount", help="Connector path for the legacy single-deployment configuration.")
        parser.add_argument("--once", action="store_true", help="Process at most one due reset and exit.")

    def handle(self, *args, **options):
        try:
            targets = configured_reset_deployments()
            if targets is None:
                scope = StagingResetScope.configured()
                if not scope.deployment_id.isascii() or not scope.deployment_id.isdecimal() or int(scope.deployment_id) < 1:
                    raise CommandError("Configure the staging queue deployment ID before starting the worker.")
                if not options["key_id"]:
                    raise CommandError("Specify --key-id for the legacy single-deployment worker.")
                client = ResetConnectorClient(
                    scope.environment_url, options["mount"] or "/connect", scope.installation_id,
                    options["key_id"], os.environ.get("CODVERTS_RESET_STAGING_SECRET", ""),
                )
            else:
                if options["key_id"] or options["mount"]:
                    raise CommandError("The reset deployments file provides the key IDs and connector paths.")
                if not targets:
                    raise CommandError("Configure at least one reset deployment before starting the worker.")
                clients = {
                    deployment_id: (target.scope, ResetConnectorClient(
                        target.scope.environment_url, target.mount, target.scope.installation_id, target.key_id, target.secret,
                    ))
                    for deployment_id, target in targets.items()
                }
        except DiscoveryError as error:
            raise CommandError(str(error)) from None
        while True:
            close_old_connections()
            worked = run_one_reset(scope, client) if targets is None else self.reconcile_due(clients, options["once"])
            if options["once"]:
                self.stdout.write("Checked one reset." if worked else "No resets due.")
                return
            if not worked:
                time.sleep(5)

    def reconcile_due(self, clients, once):
        due = set(AdminResetDispatch.objects.filter(
            remote_status="direct_pending", next_attempt_at__lte=timezone.now(),
            request__account__deployment_id__in=clients,
        ).order_by().values_list("request__account__deployment_id", flat=True).distinct())
        worked = False
        for deployment_id in due:
            scope, client = clients[deployment_id]
            if run_one_reset(scope, client, direct_only=True):
                worked = True
                if once:
                    break
        return worked
