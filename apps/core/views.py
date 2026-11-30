"""Vues HTML du socle : page d'accueil et sonde de santé."""

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from . import health as health_checks


@require_safe
def home(request: HttpRequest) -> HttpResponse:
    return render(request, "core/home.html")


@never_cache
@require_safe
def health(request: HttpRequest) -> JsonResponse:
    """Sonde pour UptimeRobot et le smoke test du déploiement : 200 si DB et Redis répondent."""
    checks = health_checks.health_report()
    healthy = all(value == "ok" for value in checks.values())
    return JsonResponse(
        {"status": "ok" if healthy else "error", "checks": checks},
        status=200 if healthy else 503,
    )
