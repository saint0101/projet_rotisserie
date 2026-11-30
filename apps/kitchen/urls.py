"""Routes des écrans HTML de l'app kitchen (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "kitchen"
urlpatterns: list[URLPattern | URLResolver] = []
