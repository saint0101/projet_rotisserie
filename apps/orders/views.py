"""Vues HTML de l'app orders."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from apps.accounts.permissions import permission_required


@permission_required("zone.operateur")
def home(request: HttpRequest) -> HttpResponse:
    """Écran d'accueil de l'espace (phase 4)."""
    return render(request, "orders/home.html", {"nav_active": "home"})
