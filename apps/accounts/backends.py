"""Connexion par PIN sur les postes partagés (EF-54, T-04)."""

from typing import Any

from django.contrib.auth.backends import ModelBackend
from django.http import HttpRequest

from .models import Role, User


class PinBackend(ModelBackend):
    """authenticate(request, username=..., pin=...) pour les rôles terrain.

    Le gérant ne se connecte pas par PIN : mot de passe + double authentification.
    Un PIN provisoire expiré (24 h) est refusé. Les échecs sont comptés par axes.
    Le terminal doit avoir été enregistré par le gérant (cookie du poste, WorkstationMiddleware).
    """

    def authenticate(  # type: ignore[override]
        self,
        request: HttpRequest | None,
        username: str | None = None,
        pin: str | None = None,
        **kwargs: Any,
    ) -> User | None:
        if not username or not pin:
            return None
        if getattr(request, "workstation", None) is None:
            return None  # PIN accepté seulement depuis un terminal enregistré par le gérant
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            User().set_pin(pin)  # temps de réponse constant (pas d'énumération des comptes)
            return None
        if user.role == Role.GERANT or user.temporary_pin_expired:
            return None
        if user.check_pin(pin) and self.user_can_authenticate(user):
            return user
        return None
