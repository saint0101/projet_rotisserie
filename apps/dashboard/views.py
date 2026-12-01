"""Vues HTML de l'app dashboard."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from apps.accounts.permissions import permission_required


@permission_required("zone.gerant")
def home(request: HttpRequest) -> HttpResponse:
    """Écran d'accueil de l'espace (phase 6)."""
    return render(request, "dashboard/home.html", {"nav_active": "home"})
