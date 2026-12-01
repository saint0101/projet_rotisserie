"""Reçus au poste (préfixe /recus/) : liste « à émettre », RNE/FNE, envoi WhatsApp (T-43 à T-45)."""

from django.urls import path

from . import views

app_name = "receipts"
urlpatterns = [
    path("", views.receipt_list, name="list"),
    path("<int:pk>/", views.receipt_list, name="detail"),
    path("<int:pk>/fiscal/", views.fiscal, name="fiscal"),
    path("<int:pk>/whatsapp/", views.whatsapp, name="whatsapp"),
    path("commandes/<int:order_pk>/emettre/", views.issue, name="issue"),
]
