"""Middlewares : poste de travail du terminal, déconnexion après inactivité (ENF-08)."""

import time
from collections.abc import Callable

from django.contrib import messages
from django.contrib.auth import logout
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect

from .models import Role, Workstation

WORKSTATION_COOKIE = "tr_poste"
LAST_ACTIVITY_KEY = "tr_last_activity"


class WorkstationMiddleware:
    """request.workstation : le poste de ce terminal (cookie posé depuis l'écran de connexion).

    Il est enregistré avec chaque changement de statut (EF-39 : heure, auteur et poste).
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        workstation = None
        workstation_id = request.get_signed_cookie(WORKSTATION_COOKIE, default=None, salt="poste")
        if workstation_id:
            workstation = Workstation.objects.filter(pk=workstation_id, is_active=True).first()
        setattr(request, "workstation", workstation)  # noqa: B010 (attribut ajouté à la requête)
        return self.get_response(request)


class SessionIdleTimeoutMiddleware:
    """Déconnecte après N minutes sans activité ; N est réglé par le gérant, par type de rôle."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            now = time.time()
            last = request.session.get(LAST_ACTIVITY_KEY)
            if last is not None and now - last > self.idle_limit_seconds(user.role):
                logout(request)
                messages.info(
                    request, "Session expirée après une période d'inactivité. Reconnectez-vous."
                )
                return redirect("accounts:login")
            request.session[LAST_ACTIVITY_KEY] = now
        return self.get_response(request)

    @staticmethod
    def idle_limit_seconds(role: str) -> int:
        from apps.settings_app.models import BusinessSettings

        s = BusinessSettings.load()
        minutes = (
            s.session_idle_minutes_manager if role == Role.GERANT else s.session_idle_minutes_staff
        )
        return minutes * 60


def workstation_of(request: HttpRequest) -> Workstation | None:
    """Poste du terminal posé par WorkstationMiddleware (None si non défini)."""
    return getattr(request, "workstation", None)
