"""Choix de la mise en page selon le rôle : espace gérant ou poste de terrain."""

from typing import Any

from django.http import HttpRequest


def layout_context(request: HttpRequest, *, nav_active: str = "") -> dict[str, Any]:
    """Contexte commun : `base_template` (gerant.html ou poste.html) et `ui_theme` (sombre en cuisine)."""
    role = getattr(request.user, "role", "")
    return {
        "base_template": "layouts/gerant.html" if role == "GERANT" else "layouts/poste.html",
        "ui_theme": "dark" if role == "CUISINE" else "light",
        "nav_active": nav_active,
    }
