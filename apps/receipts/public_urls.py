"""Lien public du justificatif (préfixe /r/) : sans connexion, jeton non devinable (EF-32)."""

from django.urls import path

from . import views

app_name = "receipts_public"
urlpatterns = [
    path("<str:token>/", views.public_receipt, name="show"),
    path("<str:token>/pdf/", views.public_pdf, name="pdf"),
]
