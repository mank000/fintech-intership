from django.contrib import admin
from django.urls import path

from operations import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "health",
        views.HealthView.as_view(),
        name="health",
    ),
    path(
        "operations",
        views.OperationCreateView.as_view(),
        name="operation-create",
    ),
    path(
        "operations/<str:operation_id>",
        views.OperationDetailView.as_view(),
        name="operation-detail",
    ),
    path(
        "operations/<str:operation_id>/events",
        views.OperationEventsView.as_view(),
        name="operation-events",
    ),
    path(
        "operations/<str:operation_id>/submit",
        views.OperationSubmitView.as_view(),
        name="operation-submit",
    ),
    path(
        "receipts",
        views.ReceiptView.as_view(),
        name="receipt",
    ),
]
