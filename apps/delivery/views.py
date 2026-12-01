"""Vues HTML de l'app delivery."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from apps.accounts.permissions import permission_required


@permission_required("zone.livreur")
def home(request: HttpRequest) -> HttpResponse:
    """Écran d'accueil de l'espace (phase 5)."""
    return render(request, "delivery/home.html", {"nav_active": "home"})
