"""Routes de l'API REST du catalogue (incluses dans config/api_urls.py)."""

from django.urls import path

from . import api_views

urlpatterns = [
    path("menu/", api_views.MenuView.as_view(), name="api-menu"),
    path(
        "products/<int:pk>/availability/",
        api_views.AvailabilityView.as_view(),
        name="api-product-availability",
    ),
]
