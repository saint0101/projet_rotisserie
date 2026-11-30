"""Routes des écrans HTML de l'app dashboard (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "dashboard"
urlpatterns: list[URLPattern | URLResolver] = []
