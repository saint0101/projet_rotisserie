"""Routes des écrans HTML de l'app payments (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "payments"
urlpatterns: list[URLPattern | URLResolver] = []
