"""HTTP-клиент внешнего платёжного провайдера."""

import httpx
from django.conf import settings

from operations import models


def create_provider_payment(operation: models.Operation):
    """Создать или повторно получить платёж с неизменным idempotency key."""
    response = httpx.post(
        f"{settings.PROVIDER_URL}/payments",
        headers={
            "Idempotency-Key": operation.operation_id,
            "X-Correlation-ID": operation.operation_id,
        },
        json={
            "operationId": operation.operation_id,
            "amount": format(operation.amount, ".2f"),
            "currency": operation.currency,
        },
        timeout=10.0,
    )
    response.raise_for_status()
    return response.json()
