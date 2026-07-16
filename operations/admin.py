from django.contrib import admin

from operations.models import DispatchIntent, Operation, OperationEvent


@admin.register(Operation)
class OperationAdmin(admin.ModelAdmin):
    list_display = (
        "operation_id",
        "amount",
        "currency",
        "status",
        "provider_payment_id",
        "created_at",
        "updated_at",
    )
    list_filter = ("status", "currency")
    search_fields = ("operation_id", "provider_payment_id", "description")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("-created_at",)


@admin.register(OperationEvent)
class OperationEventAdmin(admin.ModelAdmin):
    list_display = (
        "operation",
        "event_id",
        "type",
        "from_status",
        "to_status",
        "occurred_at",
    )
    list_filter = ("type", "from_status", "to_status")
    search_fields = ("operation__operation_id", "message")
    readonly_fields = (
        "operation",
        "event_id",
        "type",
        "from_status",
        "to_status",
        "message",
        "occurred_at",
    )
    ordering = ("operation", "event_id")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DispatchIntent)
class DispatchIntentAdmin(admin.ModelAdmin):
    list_display = (
        "operation",
        "attempt_count",
        "next_attempt_at",
        "last_attempt_at",
        "completed_at",
    )
    list_filter = ("completed_at",)
    search_fields = ("operation__operation_id", "last_error")
    readonly_fields = ("created_at",)
    ordering = ("next_attempt_at",)
