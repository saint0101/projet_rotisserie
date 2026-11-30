"""Routes des écrans HTML de l'app catalog (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "catalog"
urlpatterns: list[URLPattern | URLResolver] = []
