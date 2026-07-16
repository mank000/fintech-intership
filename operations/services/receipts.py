"""Идемпотентная транзакционная обработка callback-квитанций."""

import hashlib
import json

from django.db import transaction
from django.db.models import Max

from operations import models


class ProviderPaymentIdConflict(Exception):
    """У операции уже установлен другой идентификатор платежа провайдера."""


def calculate_receipt_fingerprint(data):
    """Получить стабильный SHA-256 для распознавания точного повтора callback."""
    canonical_payload = {
        "providerPaymentId": str(data["providerPaymentId"]),
        "operationId": data["operationId"],
        "result": data["result"],
        "message": data["message"],
        "occurredAt": data["occurredAt"].isoformat(),
    }

    encoded_payload = json.dumps(
        canonical_payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

    return hashlib.sha256(encoded_payload).hexdigest()


@transaction.atomic
def process_receipt(data):
    """Применить квитанцию и переход статуса в одной транзакции.

    Блокировка Operation сериализует конкурентные callback. Точный повтор не
    создаёт событие, а поздний противоположный результат сохраняется как
    проигнорированная квитанция и не меняет финальный статус.
    """
    operation = (
        models.Operation.objects.select_for_update()
        .filter(operation_id=data["operationId"])
        .first()
    )

    if operation is None:
        raise models.Operation.DoesNotExist

    fingerprint = calculate_receipt_fingerprint(data)

    if models.ProviderReceipt.objects.filter(fingerprint=fingerprint).exists():
        return

    if (
        operation.provider_payment_id is not None
        and operation.provider_payment_id != data["providerPaymentId"]
    ):
        raise ProviderPaymentIdConflict
    ignored = False
    ignore_reason = ""

    if operation.status == models.OperationStatus.PROCESSING:
        previous_status = operation.status
        operation.status = data["result"]

        maximum_event_id = models.OperationEvent.objects.filter(
            operation=operation,
        ).aggregate(value=Max("event_id"),)["value"]

        models.OperationEvent.objects.create(
            operation=operation,
            event_id=(maximum_event_id or 0) + 1,
            type=data["result"],
            from_status=previous_status,
            to_status=data["result"],
            message=data["message"],
        )

    elif operation.status in (
        models.OperationStatus.COMPLETED,
        models.OperationStatus.REJECTED,
    ):
        ignored = True

        if operation.status == data["result"]:
            ignore_reason = "Operation already finalized"
        else:
            ignore_reason = "Conflicting final result"

    else:
        ignored = True
        ignore_reason = "Operation is not processing"
    operation.provider_payment_id = data["providerPaymentId"]
    operation.save(
        update_fields=[
            "provider_payment_id",
            "status",
            "updated_at",
        ]
    )
    models.ProviderReceipt.objects.create(
        operation=operation,
        provider_payment_id=data["providerPaymentId"],
        result=data["result"],
        message=data["message"],
        occurred_at=data["occurredAt"],
        fingerprint=fingerprint,
        ignored=ignored,
        ignore_reason=ignore_reason,
    )
