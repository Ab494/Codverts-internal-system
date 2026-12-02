import os
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.utils import timezone

from ...account_discovery import DiscoveryError
from ...account_management_models import AdminResetDispatch
from ...account_reset_config import configured_reset_deployments
from ...account_reset_dispatch import ResetConnectorClient, direct_reset_client
from ...account_reset_queue import StagingResetScope
from ...account_reset_worker import run_one_reset
from ...models import Deployment


class Command(BaseCommand):
    help = "Reconcile authorized administrator resets for configured deployments."

    def add_arguments(self, parser):
        parser.add_argument("--key-id", help="Write key ID for the legacy single-deployment configuration.")
        parser.add_argument("--mount", help="Connector path for the legacy single-deployment configuration.")
        parser.add_argument("--saved-connections", action="store_true", help="Reconcile browser-enrolled connections.")
        parser.add_argument("--once", action="store_true", help="Process at most one due reset and exit.")

    def handle(self, *args, **options):
        if options["saved_connections"]:
            if options["key_id"] or options["mount"]:
                raise CommandError("Saved connections provide their own credentials and connector paths.")
            return self.poll(self.reconcile_saved, options["once"])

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
        reconcile = (lambda once: run_one_reset(scope, client)) if targets is None else (
            lambda once: self.reconcile_due(clients, once)
        )
        return self.poll(reconcile, options["once"])

    def poll(self, reconcile, once):
        while True:
            close_old_connections()
            worked = reconcile(once)
            if once:
                self.stdout.write("Checked one reset." if worked else "No resets due.")
                return
            if not worked:
                time.sleep(5)

    def reconcile_saved(self, once):
        due = AdminResetDispatch.objects.filter(
            remote_status="direct_pending", next_attempt_at__lte=timezone.now(),
        ).values("request__account__deployment_id")
        deployments = Deployment.objects.filter(
            pk__in=due, deploymentconnectorcredentials__isnull=False,
        ).order_by("pk")
        worked = False
        for deployment in deployments:
            try:
                client = direct_reset_client(deployment)
            except DiscoveryError:
                continue
            if client is None:
                continue
            scope = StagingResetScope(str(deployment.pk), deployment.environment_url, client.installation)
            if run_one_reset(scope, client, direct_only=True):
                worked = True
                if once:
                    break
        return worked

    def reconcile_due(self, clients, once):
        due = set(AdminResetDispatch.objects.filter(
            remote_status="direct_pending", next_attempt_at__lte=timezone.now(),
            request__account__deployment_id__in=clients,
            request__account__deployment__deploymentconnectorcredentials__isnull=True,
        ).order_by().values_list("request__account__deployment_id", flat=True).distinct())
        worked = False
        for deployment_id in due:
            scope, client = clients[deployment_id]
            if run_one_reset(scope, client, direct_only=True):
                worked = True
                if once:
                    break
        return worked
