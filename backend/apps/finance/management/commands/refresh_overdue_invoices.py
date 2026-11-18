from django.core.management.base import BaseCommand

from apps.finance.services import refresh_overdue


class Command(BaseCommand):
    help = "Mark unpaid and partly paid invoices past their due date as overdue."

    def handle(self, *args, **options):
        count = refresh_overdue()
        self.stdout.write(f"{count} invoice(s) marked overdue.")
