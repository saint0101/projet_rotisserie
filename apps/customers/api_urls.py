"""Routes de l'API REST des clients (incluses dans config/api_urls.py)."""

from django.urls import path

from . import api_views

urlpatterns = [
    path("", api_views.QuickCreateView.as_view(), name="api-customer-create"),
    path("lookup/", api_views.LookupView.as_view(), name="api-customer-lookup"),
    path("<int:pk>/reorder/", api_views.ReorderView.as_view(), name="api-customer-reorder"),
]
