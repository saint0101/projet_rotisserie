"""Routes de l'API v1 : chaque app branche ici son module `api.urls`."""

from django.urls import URLPattern, URLResolver

urlpatterns: list[URLPattern | URLResolver] = []
