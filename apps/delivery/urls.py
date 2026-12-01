"""Routes des écrans HTML de l'app delivery (préfixe /livreur/ dans config/urls.py)."""

from django.urls import path

from . import views

app_name = "delivery"
urlpatterns = [
    path("", views.home, name="home"),
]
