"""Routes des écrans HTML de l'app exports (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "exports"
urlpatterns: list[URLPattern | URLResolver] = []
