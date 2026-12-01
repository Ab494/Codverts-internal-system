import time

from django.core.management.base import BaseCommand, CommandError

from codverts_connector.admin_reset import eligible_admin, send_admin_reset_link
from codverts_connector.authentication import configuration
from codverts_connector.models import AdminResetOperation
from codverts_connector.operations import MAX_QUEUE_AGE, email_operations_enabled, operations_enabled


class Command(BaseCommand):
    help = "Process pending administrator reset operations once."

    def handle(self, *args, **options):
        config = configuration()
        if not operations_enabled(config) or not email_operations_enabled(config):
            raise CommandError("Administrator reset email operations are disabled.")
        states = AdminResetOperation.Status
        queue = AdminResetOperation.objects.filter(installation_id=config["installation_id"], status=states.QUEUED)
        now = int(time.time())
        queue.filter(created_epoch__lte=now - MAX_QUEUE_AGE).update(status=states.EXPIRED, finished_epoch=now)
        ids = list(queue.order_by("created_epoch", "pk").values_list("pk", flat=True)[:25])
        processed = 0
        for pk in ids:
            claimed = int(time.time())
            job = queue.filter(pk=pk, created_epoch__gt=claimed - MAX_QUEUE_AGE)
            if not job.update(status=states.PROCESSING, claimed_epoch=claimed):
                continue
            operation = AdminResetOperation.objects.get(pk=pk)
            try:
                if eligible_admin(operation.remote_id) is None:
                    outcome = states.TARGET_INELIGIBLE
                else:
                    delivered = send_admin_reset_link(operation.remote_id)
                    outcome = states.LINK_SENT if delivered else states.NEEDS_REVIEW
            except Exception:
                # Delivery may already have happened. Preserve the claim and never send twice.
                outcome = states.NEEDS_REVIEW
            AdminResetOperation.objects.filter(pk=pk, status=states.PROCESSING).update(
                status=outcome, finished_epoch=int(time.time()),
            )
            processed += 1
        self.stdout.write(f"Processed {processed} reset operations.")
