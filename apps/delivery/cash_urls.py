"""Caisses des livreurs (préfixe /caisses/) : dépôts au poste, clôtures validées par le gérant (EF-25)."""

from django.urls import path

from . import views

app_name = "cash"
urlpatterns = [
    path("", views.cash_board, name="board"),
    path("depot/", views.deposit, name="deposit"),
    path("<int:pk>/valider/", views.validate_closing, name="validate"),
]
