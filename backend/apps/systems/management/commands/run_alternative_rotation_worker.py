import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from ...alternative_rotation_worker import process_next_target


class Command(BaseCommand):
    help = "Execute alternative administrator rotations and reconcile receipts."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        while True:
            close_old_connections()

            processed = process_next_target()

            if options["once"]:
                return

            if not processed:
                time.sleep(5)
