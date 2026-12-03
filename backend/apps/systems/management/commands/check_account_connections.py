from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import F, Q
from django.utils import timezone

from ...account_discovery import DiscoveryError
from ...account_enrollment import verify_saved_connection
from ...models import Deployment


class Command(BaseCommand):
    help = "Check due saved Account Management connections without changing remote passwords."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=25)
        parser.add_argument("--interval-minutes", type=int, default=20)

    def handle(self, *args, **options):
        limit = options["limit"]
        interval = options["interval_minutes"]
        if not 1 <= limit <= 100 or not 1 <= interval <= 50:
            raise CommandError("Use a limit from 1 to 100 and an interval from 1 to 50 minutes.")
        cutoff = timezone.now() - timedelta(minutes=interval)
        deployments = Deployment.objects.filter(
            status=Deployment.Status.ACTIVE, deploymentconnectorcredentials__isnull=False,
        ).filter(
            Q(deploymentconnectorcredentials__last_checked_at__isnull=True)
            | Q(deploymentconnectorcredentials__last_checked_at__lte=cutoff),
        ).order_by(F("deploymentconnectorcredentials__last_checked_at").asc(nulls_first=True), "pk")
        verified = failed = 0
        for deployment in deployments[:limit]:
            try:
                verify_saved_connection(deployment)
            except DiscoveryError:
                failed += 1
            else:
                verified += 1
        self.stdout.write(f"Connections verified: {verified}. Need attention: {failed}.")
