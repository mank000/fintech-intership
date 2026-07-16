from django.db import DatabaseError, IntegrityError, connection, transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from operations import models, serializers
from operations.services.receipts import (
    ProviderPaymentIdConflict,
    process_receipt,
)


class HealthView(APIView):
    """Проверка готовности API и соединения с постоянным хранилищем."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except DatabaseError:
            return Response(
                {"status": "unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {"status": "ok"},
            status=status.HTTP_200_OK,
        )


class OperationCreateView(APIView):
    """Создание операции вместе с первым событием аудита."""

    def post(self, request):
        serializer = serializers.CreateOperationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                operation = serializer.save()

                event = models.OperationEvent(
                    operation=operation,
                    event_id=1,
                    type=models.OperationStatus.CREATED,
                    from_status=None,
                    to_status=models.OperationStatus.CREATED,
                    message="Operation created",
                )
                event.save()
        except IntegrityError:
            return Response(
                {"detail": "Operation already exists."},
                status=status.HTTP_409_CONFLICT,
            )

        response_serializer = serializers.OperationSerializer(operation)
        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class OperationDetailView(APIView):
    """Получение текущего состояния операции."""

    def get(self, request, operation_id):
        operation = get_object_or_404(
            models.Operation,
            operation_id=operation_id,
        )
        return Response(
            serializers.OperationSerializer(operation).data,
            status=status.HTTP_200_OK,
        )


class OperationEventsView(APIView):
    """Получение упорядоченной истории переходов операции."""

    def get(self, request, operation_id):
        operation = get_object_or_404(
            models.Operation,
            operation_id=operation_id,
        )
        serializer = serializers.OperationEventSerializer(
            operation.events.all(),  # type: ignore[attr-defined]
            many=True,
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )


class OperationSubmitView(APIView):
    """Атомарная фиксация единственного намерения отправки."""

    def post(self, request, operation_id):
        response_status = status.HTTP_200_OK
        with transaction.atomic():
            operation = get_object_or_404(
                models.Operation.objects.select_for_update(),
                operation_id=operation_id,
            )
            if operation.status == models.OperationStatus.CREATED:
                response_status = status.HTTP_202_ACCEPTED
                models.DispatchIntent.objects.create(
                    operation=operation,
                )
                operation.status = models.OperationStatus.PROCESSING
                operation.save(
                    update_fields=[
                        "status",
                        "updated_at",
                    ],
                )
                event = models.OperationEvent(
                    operation=operation,
                    event_id=2,
                    type=models.OperationStatus.PROCESSING,
                    from_status=models.OperationStatus.CREATED,
                    to_status=models.OperationStatus.PROCESSING,
                    message="Payment submission scheduled",
                )
                event.save()

        return Response(
            serializers.OperationSerializer(operation).data,
            status=response_status,
        )


class ReceiptView(APIView):
    """Приём callback-квитанции от провайдера."""

    def post(self, request):
        serializer = serializers.ReceiptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            process_receipt(serializer.validated_data)
        except models.Operation.DoesNotExist:
            return Response(
                {"detail": "Operation not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except ProviderPaymentIdConflict:
            return Response(
                {"detail": "Provider payment ID conflict."},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(status=status.HTTP_204_NO_CONTENT)
