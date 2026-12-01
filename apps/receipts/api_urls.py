"""Routes de l'API REST de l'app receipts (incluses dans config/api_urls.py)."""

from django.urls import path

from . import api_views

urlpatterns = [
    path("pending/", api_views.PendingView.as_view(), name="api-receipts-pending"),
    path("<int:pk>/fiscal/", api_views.FiscalView.as_view(), name="api-receipt-fiscal"),
]
