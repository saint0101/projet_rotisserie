"""Routes des écrans HTML de l'app orders (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "orders"
urlpatterns: list[URLPattern | URLResolver] = []
