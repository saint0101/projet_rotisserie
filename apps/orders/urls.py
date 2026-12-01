"""Routes des écrans HTML de l'app orders (préfixe /operateur/ dans config/urls.py)."""

from django.urls import path

from . import views

app_name = "orders"
urlpatterns = [
    path("", views.home, name="home"),
]
