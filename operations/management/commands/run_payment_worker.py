import time

from django.core.management.base import BaseCommand

from operations.services.dispatch import process_next_intent


class Command(BaseCommand):
    help = "Process pending payments dispatch intents"

    def handle(self, *args, **options):
        self.stdout.write("Payment worker started")
        while True:
            # Обработка состоит из трёх этапов:
            # 1. Захват задачи в БД.
            # 2. HTTP-запрос без транзакции.
            # 3. Сохранение результата в БД.

            processed = process_next_intent()

            if not processed:
                time.sleep(1)
