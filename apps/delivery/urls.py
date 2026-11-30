"""Routes des écrans HTML de l'app delivery (incluses dans config/urls.py)."""

from django.urls import URLPattern, URLResolver

app_name = "delivery"
urlpatterns: list[URLPattern | URLResolver] = []
