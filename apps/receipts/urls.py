"""Routes des écrans HTML de l'app receipts (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "receipts"
urlpatterns: list[URLPattern | URLResolver] = []
