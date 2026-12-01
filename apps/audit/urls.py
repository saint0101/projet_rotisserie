"""Routes du journal d'audit (préfixe /gerant/journal/)."""

from django.urls import path

from . import views

app_name = "audit"
urlpatterns = [
    path("", views.entry_list, name="list"),
]
