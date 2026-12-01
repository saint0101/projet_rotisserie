"""Routes de l'écran Exports (préfixe /gerant/exports/)."""

from django.urls import path

from . import views

app_name = "exports"
urlpatterns = [
    path("", views.index, name="index"),
    path("<slug:dataset>.<str:fmt>", views.download, name="download"),
]
