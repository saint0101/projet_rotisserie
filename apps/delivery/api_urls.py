"""Routes de l'API REST de l'app delivery (incluses dans config/api_urls.py)."""

from django.urls import path

from . import api_views

urlpatterns = [
    path("orders/<int:pk>/assign/", api_views.AssignView.as_view(), name="api-delivery-assign"),
    path("runs/", api_views.MyRunsView.as_view(), name="api-delivery-runs"),
]
