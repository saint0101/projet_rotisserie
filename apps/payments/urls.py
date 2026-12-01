"""Encaissement au poste (préfixe /paiements/) : T-38, T-39."""

from django.urls import path

from . import views

app_name = "payments"
urlpatterns = [
    path("commandes/<int:pk>/", views.collect, name="collect"),
    path("commandes/<int:pk>/sans-encaissement/", views.waive, name="waive"),
]
