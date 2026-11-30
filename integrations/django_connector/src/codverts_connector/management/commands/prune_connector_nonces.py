from django.core.management.base import BaseCommand
from django.utils import timezone

from codverts_connector.models import RequestNonce


class Command(BaseCommand):
    help = "Remove expired replay protection records."

    def handle(self, *args, **options):
        count, _ = RequestNonce.objects.filter(expires_at__lte=timezone.now()).delete()
        self.stdout.write(f"Removed {count} expired connector nonces.")
