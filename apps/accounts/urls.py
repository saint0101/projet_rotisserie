"""Routes des écrans HTML de l'app accounts (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "accounts"
urlpatterns: list[URLPattern | URLResolver] = []
