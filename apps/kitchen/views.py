"""Écran de production (T-26 à T-30) : file par ordre d'arrivée, Commencer / Terminer, retards, totaux."""

from collections import Counter
from dataclasses import dataclass

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.middleware import workstation_of
from apps.accounts.permissions import permission_required
from apps.core.layout import layout_context
from apps.orders import transitions
from apps.orders.models import Order, OrderStatus
from apps.settings_app.models import BusinessSettings


@dataclass
class KitchenCard:
    order: Order
    waiting_minutes: int
    is_late: bool  # au-delà du seuil paramétré (EF-19)


def _queue_context() -> dict:
    settings_ = BusinessSettings.load()
    now = timezone.now()
    orders = list(
        Order.objects.in_kitchen_queue()
        .select_related("channel")
        .prefetch_related("lines__options")
    )
    product_totals: Counter[str] = Counter()
    option_totals: Counter[str] = Counter()
    cards = []
    for order in orders:
        waiting = int((now - (order.validated_at or now)).total_seconds() // 60)
        cards.append(KitchenCard(order, waiting, waiting >= settings_.kitchen_alert_minutes))
        for line in order.lines.all():
            product_totals[line.product_name] += line.quantity
            for option in line.options.all():
                if (
                    option.price_delta
                ):  # suppléments à préparer (attiéké, alloco…), pas « Sans » ni « Normale »
                    option_totals[option.option_name] += line.quantity
    return {
        "cards": cards,
        "late_count": sum(card.is_late for card in cards),
        "product_totals": product_totals.most_common(),
        "option_totals": option_totals.most_common(),
        "alert_minutes": settings_.kitchen_alert_minutes,
        "ticket_enabled": settings_.kitchen_ticket_enabled,
    }


@permission_required("zone.cuisine")
def home(request: HttpRequest) -> HttpResponse:
    return render(
        request,
        "kitchen/home.html",
        {**_queue_context(), **layout_context(request, nav_active="home"), "ui_theme": "dark"},
    )


@permission_required("zone.cuisine")
def queue(request: HttpRequest) -> HttpResponse:
    """Fragment rechargé par HTMX à chaque événement temps réel (et toutes les 20 s en secours)."""
    return render(request, "kitchen/partials/queue.html", _queue_context())


@require_POST
@permission_required("kitchen.progress")
def advance(request: HttpRequest, pk: int) -> HttpResponse:
    """Commencer (Validée → En préparation) ou Terminer (→ Prête) en 1 toucher (EF-18)."""
    target = request.POST.get("to")
    if target not in (OrderStatus.EN_PREPARATION, OrderStatus.PRETE):
        raise Http404
    try:
        transitions.apply(
            pk, target, request.user, workstation=workstation_of(request), request=request
        )
    except transitions.TransitionError as exc:
        messages.error(request, str(exc))
    if getattr(request, "htmx", False):
        return render(request, "kitchen/partials/queue.html", _queue_context())
    return redirect("kitchen:home")


@permission_required("zone.cuisine")
def ticket(request: HttpRequest, pk: int) -> HttpResponse:
    """Ticket de production imprimable 80 mm (EF-37, optionnel : réglage du gérant)."""
    if not BusinessSettings.load().kitchen_ticket_enabled:
        raise Http404
    order = get_object_or_404(
        Order.objects.select_related("channel").prefetch_related("lines__options"), pk=pk
    )
    return render(request, "kitchen/ticket.html", {"order": order})
