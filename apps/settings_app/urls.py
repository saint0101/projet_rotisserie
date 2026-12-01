"""Routes de l'écran Paramètres (préfixe /gerant/parametres/)."""

from django.urls import path

from . import views

app_name = "settings_app"
urlpatterns = [
    path("", views.edit, name="edit"),
]
