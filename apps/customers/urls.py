"""Routes des écrans HTML de l'app customers (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "customers"
urlpatterns: list[URLPattern | URLResolver] = []
