from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class OperationStatus(models.TextChoices):
    """Класс для хранения статусов операций."""

    CREATED = "CREATED", "Created"
    PROCESSING = "PROCESSING", "Processing"
    COMPLETED = "COMPLETED", "Completed"
    REJECTED = "REJECTED", "Rejected"


class Currency(models.TextChoices):
    """Поддерживаемые валюты."""

    RUB = "RUB", "Российский рубль"


class ReceiptResult(models.TextChoices):
    COMPLETED = "COMPLETED", "Completed"
    REJECTED = "REJECTED", "Rejected"


class Operation(models.Model):
    """Модель операции."""

    operation_id = models.CharField(
        verbose_name="Идентификатор операции",
        max_length=255,
        primary_key=True,
    )  # not uuid
    amount = models.DecimalField(
        verbose_name="Количество",
        max_digits=10,
        decimal_places=2,
        validators=[
            MinValueValidator(
                Decimal("0.01"),
            )
        ],  # положительное число!
    )
    currency = models.CharField(
        verbose_name="Валюта",
        max_length=3,
        choices=Currency.choices,
        default=Currency.RUB,
    )
    description = models.CharField(
        verbose_name="Краткое описание операции",
        max_length=255,
    )
    provider_payment_id = models.UUIDField(
        verbose_name="ID внешнего провайдера",
        null=True,
        blank=True,
        unique=True,
    )

    status = models.CharField(
        verbose_name="Текущее состояние",
        max_length=10,
        choices=OperationStatus.choices,
        default=OperationStatus.CREATED,
    )

    created_at = models.DateTimeField(
        verbose_name="Время создания операции",
        auto_now_add=True,
    )
    updated_at = models.DateTimeField(
        verbose_name="Время изменения состояния операции",
        auto_now=True,
    )


class OperationEvent(models.Model):
    """История изменений состояния операции."""

    operation = models.ForeignKey(
        "operations.Operation",
        verbose_name="Операция",
        on_delete=models.CASCADE,
        related_name="events",
    )
    event_id = models.PositiveSmallIntegerField(
        "Идентификатор события",
    )
    type = models.CharField(
        verbose_name="Тип",
        max_length=50,
    )
    from_status = models.CharField(
        verbose_name="Изначальное состояние",
        max_length=10,
        choices=OperationStatus.choices,
        null=True,
    )
    to_status = models.CharField(
        verbose_name="Измененное состояние",
        max_length=10,
        choices=OperationStatus.choices,
    )
    message = models.CharField(
        "Сообщение",
        max_length=255,
    )
    occurred_at = models.DateTimeField(
        "Дата и время события", auto_now_add=True
    )

    class Meta:
        ordering = ["event_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["operation", "event_id"],
                name="unique_event_id_per_operation",
            )
        ]


class DispatchIntent(models.Model):
    """Надёжно сохранённое намерение отправить одну операцию провайдеру."""

    operation = models.OneToOneField(
        "operations.Operation",
        on_delete=models.CASCADE,
        related_name="dispatch_intent",
    )
    attempt_count = models.PositiveSmallIntegerField(
        "Попытка",
        default=0,
    )
    next_attempt_at = models.DateTimeField(
        "Следующая попытка", default=timezone.now
    )
    last_attempt_at = models.DateTimeField(
        "Последняя попытка",
        null=True,
        blank=True,
    )
    last_error = models.TextField(
        "Текст последней ошибки",
        blank=True,
    )
    created_at = models.DateTimeField(
        "Дата и время создания",
        auto_now_add=True,
    )
    completed_at = models.DateTimeField(
        "Дата успешной отправки",
        null=True,
        blank=True,
    )
    lease_expires_at = models.DateTimeField(
        "Время окончания захвата задачи воркером",
        null=True,
        blank=True,
    )
    retry_exhausted_at = models.DateTimeField(
        "Время исчерпования попыток",
        null=True,
        blank=True,
    )


class ProviderReceipt(models.Model):
    """Полученная квитанция провайдера, включая проигнорированные повторы."""

    operation = models.ForeignKey(
        Operation,
        on_delete=models.CASCADE,
        related_name="receipts",
    )
    provider_payment_id = models.UUIDField(
        "ID платежа провайдера",
    )
    result = models.CharField(
        "Результат",
        max_length=10,
        choices=ReceiptResult.choices,
    )
    message = models.CharField(
        "Сообщение",
        max_length=255,
    )
    occurred_at = models.DateTimeField(
        "Время события у провайдера",
    )
    received_at = models.DateTimeField(
        "Время получения квитанции",
        auto_now_add=True,
    )
    fingerprint = models.CharField(
        "Отпечаток квитанции",
        max_length=64,
        unique=True,
    )
    ignored = models.BooleanField(
        "Квитанция проигнорирована",
        default=False,
    )
    ignore_reason = models.CharField(
        "Причина игнорирования",
        max_length=255,
        blank=True,
    )
