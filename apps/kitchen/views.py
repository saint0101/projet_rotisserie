"""Vues HTML de l'app kitchen."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from apps.accounts.permissions import permission_required


@permission_required("zone.cuisine")
def home(request: HttpRequest) -> HttpResponse:
    """Écran d'accueil de l'espace (phase 4)."""
    return render(request, "kitchen/home.html", {"nav_active": "home"})
