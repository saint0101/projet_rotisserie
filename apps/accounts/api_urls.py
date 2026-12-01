"""Routes de l'API REST de l'app accounts (incluses dans config/api_urls.py)."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from . import api_views

router = SimpleRouter()
router.register("users", api_views.UserViewSet, basename="user")

urlpatterns = [
    path("me/", api_views.MeView.as_view(), name="api-me"),
    *router.urls,
]
