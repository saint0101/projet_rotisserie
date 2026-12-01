"""Routes de l'API REST de l'app payments (incluses dans config/api_urls.py)."""

from django.urls import path

from . import api_views

urlpatterns = [
    path("orders/<int:pk>/", api_views.RecordPaymentView.as_view(), name="api-payment-record"),
]
