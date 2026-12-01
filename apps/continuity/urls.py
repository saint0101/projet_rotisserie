"""Mode dégradé papier (préfixe /ressaisie/) : T-60, EF-57."""

from django.urls import path

from . import views

app_name = "continuity"
urlpatterns = [
    path("", views.index, name="index"),
    path("panne/debut/", views.start, name="start"),
    path("panne/fin/", views.end, name="end"),
    path("nouvelle/", views.entry, name="entry"),
    path("nouvelle/valider/", views.submit, name="submit"),
]
