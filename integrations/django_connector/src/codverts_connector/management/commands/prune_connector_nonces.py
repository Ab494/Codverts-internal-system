import time

from django.core.management.base import BaseCommand

from codverts_connector.authentication import nonce_timestamp

from codverts_connector.models import RequestNonce


class Command(BaseCommand):
    help = "Remove expired replay protection records."

    def handle(self, *args, **options):
        count, _ = RequestNonce.objects.filter(expires_at__lte=nonce_timestamp(time.time())).delete()
        self.stdout.write(f"Removed {count} expired connector nonces.")
