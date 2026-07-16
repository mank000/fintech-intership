import re
from decimal import Decimal

from rest_framework import serializers

from operations import models


class DecimalStringField(serializers.DecimalField):
    """Строковый формат amount."""

    default_error_messages = {
        "not_string": "Expected a decimal string.",
        "invalid_format": "Expected a positive decimal string with at most two decimal places.",
    }

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("not_string")
        if re.fullmatch(r"\d+(?:\.\d{1,2})?", data) is None:
            self.fail("invalid_format")
        return super().to_internal_value(data)


class CreateOperationSerializer(serializers.ModelSerializer):
    operationId = serializers.CharField(
        source="operation_id",
        max_length=255,
    )
    amount = DecimalStringField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    class Meta:
        model = models.Operation
        fields = (
            "operationId",
            "amount",
            "currency",
            "description",
        )


class OperationSerializer(serializers.ModelSerializer):
    providerPaymentId = serializers.UUIDField(
        source="provider_payment_id",
        read_only=True,
        allow_null=True,
    )
    operationId = serializers.CharField(
        source="operation_id",
        read_only=True,
    )

    class Meta:
        model = models.Operation
        fields = CreateOperationSerializer.Meta.fields + (
            "status",
            "providerPaymentId",
        )


class OperationEventSerializer(serializers.ModelSerializer):
    eventId = serializers.IntegerField(
        source="event_id",
        read_only=True,
    )
    fromStatus = serializers.CharField(
        source="from_status",
        read_only=True,
        allow_null=True,
    )
    toStatus = serializers.CharField(
        source="to_status",
        read_only=True,
    )
    occurredAt = serializers.DateTimeField(
        source="occurred_at",
        read_only=True,
    )

    class Meta:
        model = models.OperationEvent
        fields = (
            "eventId",
            "type",
            "fromStatus",
            "toStatus",
            "message",
            "occurredAt",
        )


class ReceiptSerializer(serializers.Serializer):
    """
    Здесь намеренно используется обычный Serializer, а не ModelSerializer:
    входной operationId ещё нужно найти в БД и заблокировать,
    а не сразу сохранять как модель.
    """

    providerPaymentId = serializers.UUIDField()
    operationId = serializers.CharField(max_length=255)
    result = serializers.ChoiceField(
        choices=models.ReceiptResult.choices,
    )
    message = serializers.CharField(max_length=255)
    occurredAt = serializers.DateTimeField()
