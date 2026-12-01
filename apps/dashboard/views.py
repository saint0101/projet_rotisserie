"""Pilotage (T-48, T-49) : opérations en direct, tableau « Journée », rapprochement hebdomadaire."""

import datetime as dt

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from apps.accounts.permissions import permission_required
from apps.continuity.backups import status as backup_status
from apps.core.layout import layout_context

from . import services


def _date(value: str | None, default: dt.date) -> dt.date:
    try:
        return dt.date.fromisoformat(value or "")
    except ValueError:
        return default


def _int(value: str | None) -> int | None:
    digits = "".join(ch for ch in (value or "") if ch.isdigit())
    return int(digits) if digits else None


@permission_required("dashboard.view")
def home(request: HttpRequest) -> HttpResponse:
    """« En direct » : statuts, retards, livreurs, épuisés (CDC §6.2), rafraîchi en temps réel."""
    return render(
        request,
        "dashboard/home.html",
        {
            **services.live(),
            "backup": backup_status(),
            **layout_context(request, nav_active="home"),
        },
    )


@permission_required("dashboard.view")
def live_fragment(request: HttpRequest) -> HttpResponse:
    return render(
        request, "dashboard/partials/live.html", {**services.live(), "backup": backup_status()}
    )


@permission_required("dashboard.view")
def journee(request: HttpRequest) -> HttpResponse:
    """KPI-01 à KPI-15, aujourd'hui jusqu'à maintenant contre hier à la même heure (EF-38)."""
    today = timezone.localdate()
    day = min(_date(request.GET.get("jour"), today), today)
    return render(
        request,
        "dashboard/journee.html",
        {
            "d": services.journee(day),
            "day": day,
            "is_today": day == today,
            "previous_day": day - dt.timedelta(days=1),
            "next_day": day + dt.timedelta(days=1) if day < today else None,
            **layout_context(request, nav_active="journee"),
        },
    )


@permission_required("dashboard.view")
def rapprochement(request: HttpRequest) -> HttpResponse:
    """KPI-16 : le gérant recopie les totaux des relevés ; l'outil montre ce qui manque (T-49)."""
    default = services.week_start(timezone.localdate() - dt.timedelta(days=7))
    monday = services.week_start(_date(request.GET.get("semaine"), default))
    if request.method == "POST":
        values = {}
        for channel in services.reconciliation_sources():
            orders = _int(request.POST.get(f"orders_{channel.pk}"))
            amount = _int(request.POST.get(f"amount_{channel.pk}"))
            if orders is not None and amount is not None:
                values[channel.pk] = (orders, amount)
        saved = services.save_statements(
            request.user, monday, values, note=request.POST.get("note", "")
        )
        messages.success(
            request, f"Rapprochement enregistré ({saved} relevé{'s' if saved > 1 else ''})."
        )
        return redirect(f"{request.path}?semaine={monday.isoformat()}")
    return render(
        request,
        "dashboard/rapprochement.html",
        {
            "r": services.reconciliation(monday),
            "previous_week": monday - dt.timedelta(days=7),
            "next_week": monday + dt.timedelta(days=7)
            if monday + dt.timedelta(days=7) <= timezone.localdate()
            else None,
            **layout_context(request, nav_active="rapprochement"),
        },
    )
