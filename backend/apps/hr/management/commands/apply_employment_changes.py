from django.core.management.base import BaseCommand

from apps.hr.services import apply_due_records


class Command(BaseCommand):
    help = "Apply due employment records to employee profiles."

    def handle(self, *args, **options):
        count = apply_due_records()
        self.stdout.write(f"Updated employee profiles: {count}")
