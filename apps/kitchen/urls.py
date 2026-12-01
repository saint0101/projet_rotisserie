"""Routes des écrans HTML de l'app kitchen (préfixe /cuisine/ dans config/urls.py)."""

from django.urls import path

from . import views

app_name = "kitchen"
urlpatterns = [
    path("", views.home, name="home"),
]
