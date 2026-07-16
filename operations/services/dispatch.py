"""Надёжная отправка сохранённых платёжных намерений провайдеру."""

import random
from datetime import timedelta

import httpx
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from operations.models import DispatchIntent, Operation
from operations.provider import create_provider_payment

LEASE_DURATION = timedelta(seconds=30)
MAX_ATTEMPTS = 3
MAX_RETRY_DELAY = 8


@transaction.atomic
def claim_next_intent():
    """Атомарно забронировать одну готовую задачу и вернуть её идентификатор.

    Строковая блокировка действует только до commit. Lease продолжает защищать
    задачу, пока HTTP-запрос выполняется уже без открытой транзакции.
    """
    now = timezone.now()
    intent = (
        DispatchIntent.objects.select_for_update(skip_locked=True)
        .filter(
            completed_at__isnull=True,
            retry_exhausted_at__isnull=True,
            next_attempt_at__lte=now,
        )
        .filter(
            Q(lease_expires_at__isnull=True) | Q(lease_expires_at__lte=now)
        )
        .order_by(
            "next_attempt_at",
            "pk",
        )
        .first()
    )
    if intent is None:
        return None

    intent.lease_expires_at = now + LEASE_DURATION
    intent.attempt_count += 1
    intent.last_attempt_at = now
    intent.save(
        update_fields=[
            "lease_expires_at",
            "attempt_count",
            "last_attempt_at",
        ]
    )
    return intent.pk


def process_next_intent():
    """Обработать одно доступное намерение или сообщить, что очередь пуста."""
    intent_id = claim_next_intent()

    if intent_id is None:
        return False

    process_claimed_intent(intent_id)
    return True


def process_claimed_intent(intent_id):
    """Вызвать провайдера вне транзакции и зафиксировать результат попытки."""
    intent = DispatchIntent.objects.select_related("operation").get(
        pk=intent_id
    )
    try:
        result = create_provider_payment(intent.operation)
    except httpx.TransportError as error:
        schedule_retry(intent_id, error)
        return
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 503:
            schedule_retry(intent_id, error)
        else:
            mark_intent_failed(intent_id, error)
        return
    mark_intent_completed(
        intent_id=intent_id,
        provider_payment_id=result["providerPaymentId"],
    )


@transaction.atomic
def mark_intent_failed(intent_id, error):
    """Остановить повторы после неповторяемой HTTP-ошибки."""
    intent = DispatchIntent.objects.select_for_update().get(pk=intent_id)

    intent.lease_expires_at = None
    intent.retry_exhausted_at = timezone.now()
    intent.last_error = str(error)
    intent.save(
        update_fields=[
            "lease_expires_at",
            "retry_exhausted_at",
            "last_error",
        ]
    )


@transaction.atomic
def mark_intent_completed(intent_id, provider_payment_id):
    """Сохранить ответ провайдера, не изменяя финальный статус операции.

    Callback мог завершить операцию раньше HTTP-ответа, поэтому здесь
    обновляются только providerPaymentId и техническое состояние intent.
    """
    intent = DispatchIntent.objects.select_for_update().get(pk=intent_id)

    operation = Operation.objects.select_for_update().get(
        pk=intent.operation_id,  # type: ignore[attr-defined]
    )
    now = timezone.now()

    if operation.provider_payment_id is None:
        operation.provider_payment_id = provider_payment_id
        operation.save(
            update_fields=[
                "provider_payment_id",
                "updated_at",
            ]
        )

    intent.completed_at = now
    intent.lease_expires_at = None
    intent.last_error = ""
    intent.save(
        update_fields=[
            "completed_at",
            "lease_expires_at",
            "last_error",
        ]
    )


@transaction.atomic
def schedule_retry(intent_id, error):
    """Запланировать ограниченный retry с exponential backoff и jitter."""
    intent = DispatchIntent.objects.select_for_update().get(pk=intent_id)
    now = timezone.now()

    intent.lease_expires_at = None
    intent.last_error = str(error)

    if intent.attempt_count >= MAX_ATTEMPTS:
        intent.retry_exhausted_at = now
    else:
        base_delay = min(
            2 ** (intent.attempt_count - 1),
            MAX_RETRY_DELAY,
        )
        jitter = random.uniform(0, 0.5)

        intent.next_attempt_at = now + timedelta(seconds=base_delay + jitter)

    intent.save(
        update_fields=[
            "lease_expires_at",
            "last_error",
            "retry_exhausted_at",
            "next_attempt_at",
        ]
    )
