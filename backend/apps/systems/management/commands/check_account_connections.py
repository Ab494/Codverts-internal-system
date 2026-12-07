from datetime import timedelta
from time import sleep

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.db.models import F, Q
from django.utils import timezone

from ...account_discovery import DiscoveryError
from ...account_enrollment import verify_saved_connection
from ...account_management_models import DeploymentConnectionCode
from ...models import Deployment


class Command(BaseCommand):
    help = "Check due saved Account Management connections without changing remote passwords."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=25)
        parser.add_argument("--interval-minutes", type=int, default=20)
        parser.add_argument("--deployment", type=int, help="Restrict checks to one deployment ID.")
        parser.add_argument("--watch", action="store_true", help="Repeat checks every five minutes.")

    def handle(self, *args, **options):
        limit = options["limit"]
        interval = options["interval_minutes"]
        if not 1 <= limit <= 100 or not 1 <= interval <= 50:
            raise CommandError("Use a limit from 1 to 100 and an interval from 1 to 50 minutes.")
        while True:
            self.check_due(limit, interval, options["deployment"])
            if not options["watch"]:
                return
            sleep(300)
            close_old_connections()

    def check_due(self, limit, interval, deployment_id):
        now = timezone.now()
        expired = DeploymentConnectionCode.objects.filter(expires_at__lte=now)
        if deployment_id is not None:
            expired = expired.filter(deployment_id=deployment_id)
        expired.delete()
        cutoff = now - timedelta(minutes=interval)
        deployments = Deployment.objects.filter(
            status=Deployment.Status.ACTIVE, deploymentconnectorcredentials__isnull=False,
        ).exclude(deploymentconnectorcredentials__encrypted_credentials="").filter(
            Q(deploymentconnectorcredentials__last_checked_at__isnull=True)
            | Q(deploymentconnectorcredentials__last_checked_at__lte=cutoff),
        ).order_by(F("deploymentconnectorcredentials__last_checked_at").asc(nulls_first=True), "pk")
        if deployment_id is not None:
            deployments = deployments.filter(pk=deployment_id)
        verified = failed = 0
        for deployment in deployments[:limit]:
            try:
                verify_saved_connection(deployment)
            except DiscoveryError:
                failed += 1
            else:
                verified += 1
        self.stdout.write(f"Connections verified: {verified}. Need attention: {failed}.")
