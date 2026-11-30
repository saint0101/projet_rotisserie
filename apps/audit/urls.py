"""Routes des écrans HTML de l'app audit (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "audit"
urlpatterns: list[URLPattern | URLResolver] = []
