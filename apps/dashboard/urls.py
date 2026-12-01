"""Routes des écrans HTML de l'app dashboard (préfixe /gerant/ dans config/urls.py)."""

from django.urls import path

from . import views

app_name = "dashboard"
urlpatterns = [
    path("", views.home, name="home"),
]
