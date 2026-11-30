"""Routes des écrans HTML de l'app settings_app (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "settings_app"
urlpatterns: list[URLPattern | URLResolver] = []
