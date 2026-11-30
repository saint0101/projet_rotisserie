"""Routes des écrans HTML de l'app continuity (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "continuity"
urlpatterns: list[URLPattern | URLResolver] = []
