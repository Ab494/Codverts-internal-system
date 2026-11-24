from django.core.management.base import BaseCommand

from apps.finance.services import generate_due


class Command(BaseCommand):
    help = "Create draft renewal invoices for every active plan that is inside its notice window."

    def handle(self, *args, **options):
        created = generate_due()
        self.stdout.write(f"{len(created)} renewal invoice(s) generated.")
        for invoice in created:
            self.stdout.write(f"  {invoice.reference} for {invoice.client.name}")
