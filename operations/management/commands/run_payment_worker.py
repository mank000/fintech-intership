import time

from django.core.management.base import BaseCommand

from operations.services.dispatch import process_next_intent


class Command(BaseCommand):
    """Долгоживущий worker, опрашивающий очередь намерений в PostgreSQL."""

    help = "Process pending payments dispatch intents"

    def handle(self, *args, **options):
        self.stdout.write("Payment worker started")
        while True:
            processed = process_next_intent()

            if not processed:
                time.sleep(1)
