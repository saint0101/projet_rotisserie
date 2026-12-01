"""Écrans de livraison : application livreur (mobile), affectation au poste, caisses (T-32 à T-36)."""

from typing import Any
from urllib.parse import quote

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.middleware import workstation_of
from apps.accounts.permissions import permission_required
from apps.core.layout import layout_context
from apps.orders import transitions
from apps.orders.models import Order, OrderStatus
from apps.payments.models import PaymentMethod, PaymentStatus
from apps.payments.services import PaymentError, cash_refusal

from . import services
from .models import CashSession

S = OrderStatus
COURIER_METHODS = [
    PaymentMethod.ESPECES,
    PaymentMethod.WAVE,
    PaymentMethod.ORANGE_MONEY,
    PaymentMethod.MTN_MOMO,
    PaymentMethod.MOOV,
]


def _int(value: Any) -> int | None:
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    return int(digits) if digits else None


def amount_due(order: Order) -> int:
    """Montant à encaisser à la porte (0 si payée ou si le gérant a autorisé une exception)."""
    if order.payment_status == PaymentStatus.PAYE or order.payment_waiver_reason_id:
        return 0
    return order.total


def maps_url(order: Order) -> str:
    query = " ".join(
        x for x in (order.delivery_details, order.delivery_neighborhood, "Abidjan") if x
    )
    return f"https://www.google.com/maps/search/?api=1&query={quote(query)}"


# ------------------------------------------------------------------ application livreur
def _my_order(request: HttpRequest, pk: int) -> Order:
    return get_object_or_404(
        Order.objects.select_related("channel", "delivery_zone", "delivery").prefetch_related(
            "lines__options", "events"
        ),
        pk=pk,
        delivery__courier=request.user,
    )


def _runs_context(request: HttpRequest) -> dict[str, Any]:
    groups = services.runs_for(request.user)
    return {
        "groups": groups,
        "departable": [o for o in groups["ready"] if amount_due(o) == 0 or not cash_refusal(o)],
        "to_collect": services.cash_to_collect(request.user),
        "cash": services.cash_position(request.user),
    }


@permission_required("zone.livreur")
def home(request: HttpRequest) -> HttpResponse:
    return render(
        request,
        "delivery/home.html",
        {**_runs_context(request), **layout_context(request, nav_active="courses")},
    )


@permission_required("zone.livreur")
def runs(request: HttpRequest) -> HttpResponse:
    """Fragment HTMX « Mes courses » (temps réel + rafraîchissement toutes les 20 s)."""
    return render(request, "delivery/partials/runs.html", _runs_context(request))


@permission_required("zone.livreur")
def run_detail(request: HttpRequest, pk: int) -> HttpResponse:
    order = _my_order(request, pk)
    due = amount_due(order)
    attempt = (
        order.delivery.attempts.select_related("failure_reason").order_by("-number").first()
        if hasattr(order, "delivery")
        else None
    )
    return render(
        request,
        "delivery/run.html",
        {
            "order": order,
            "due": due,
            "cash_refused": cash_refusal(order) if due else None,
            "maps_url": maps_url(order),
            "methods": [(m.value, m.label) for m in COURIER_METHODS],
            "attempt": attempt,
            **layout_context(request, nav_active="courses"),
        },
    )


def _apply(request: HttpRequest, order: Order, target: str, **kwargs: Any) -> bool:
    try:
        transitions.apply(
            order.pk,
            target,
            request.user,
            workstation=workstation_of(request),
            request=request,
            **kwargs,
        )
    except transitions.TransitionError as exc:
        messages.error(request, str(exc))
        return False
    return True


@require_POST
@permission_required("zone.livreur")
def depart(request: HttpRequest, pk: int) -> HttpResponse:
    order = _my_order(request, pk)
    if _apply(request, order, S.EN_LIVRAISON):
        messages.success(request, f"#{order.short_number} : partie.")
    return redirect("delivery:run", pk=pk)


@require_POST
@permission_required("zone.livreur")
def depart_all(request: HttpRequest) -> HttpResponse:
    """« Je pars avec les N » : chaque commande garde ses propres statuts (RG-06)."""
    left = []
    for order in services.runs_for(request.user)["ready"]:
        if _apply(request, order, S.EN_LIVRAISON):
            left.append(f"#{order.short_number}")
    if left:
        messages.success(request, f"Parti avec {', '.join(left)}.")
    return redirect("delivery:home")


@require_POST
@permission_required("zone.livreur")
def deliver(request: HttpRequest, pk: int) -> HttpResponse:
    order = _my_order(request, pk)
    method = request.POST.get("method", "") if amount_due(order) else ""
    try:
        services.complete_delivery(
            order.pk,
            request.user,
            method=method,
            reference=request.POST.get("reference", ""),
            cash_received=_int(request.POST.get("cash_received")),
            request=request,
        )
    except (PaymentError, services.DeliveryError, transitions.TransitionError) as exc:
        messages.error(request, str(exc))
        return redirect("delivery:run", pk=pk)
    messages.success(request, f"#{order.short_number} : livrée.")
    return redirect("delivery:home")


@permission_required("zone.livreur")
def fail(request: HttpRequest, pk: int) -> HttpResponse:
    order = _my_order(request, pk)
    if request.method == "POST":
        reason = services.failure_reasons().filter(pk=_int(request.POST.get("reason")) or 0).first()
        if _apply(request, order, S.ECHEC, reason=reason, note=request.POST.get("note", "")):
            messages.warning(
                request,
                f"#{order.short_number} : échec enregistré. Rapportez la commande au restaurant.",
            )
            return redirect("delivery:home")
    return render(
        request,
        "delivery/fail.html",
        {
            "order": order,
            "reasons": services.failure_reasons(),
            **layout_context(request, nav_active="courses"),
        },
    )


@permission_required("zone.livreur")
def my_cash(request: HttpRequest) -> HttpResponse:
    courier: Any = request.user
    cash = services.cash_position(courier)
    payments = deposits = []
    if cash.session is not None:
        payments = list(cash.session.payments.select_related("order").order_by("received_at"))
        deposits = list(cash.session.deposits.select_related("received_by"))
    return render(
        request,
        "delivery/cash.html",
        {
            "cash": cash,
            "payments": payments,
            "deposits": deposits,
            "to_collect": services.cash_to_collect(courier),
            "out": Order.objects.filter(delivery__courier=courier, status=S.EN_LIVRAISON).count(),
            "pending": CashSession.objects.filter(
                courier=courier, status=CashSession.Status.A_VALIDER
            ),
            **layout_context(request, nav_active="caisse"),
        },
    )


@require_POST
@permission_required("zone.livreur")
def close_cash(request: HttpRequest) -> HttpResponse:
    remitted = _int(request.POST.get("remitted"))
    if remitted is None:
        messages.error(request, "Indiquez les espèces remises.")
        return redirect("delivery:cash")
    try:
        session = services.close_cash_session(request.user, remitted, request=request)
    except services.DeliveryError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request, "Caisse clôturée : le gérant valide la clôture et l'écart éventuel."
        )
        if session.difference:
            messages.warning(request, "Écart constaté : il est signalé au gérant.")
    return redirect("delivery:cash")


# ------------------------------------------------------------------ poste opérateur
@require_POST
@permission_required("delivery.assign")
def assign(request: HttpRequest, pk: int) -> HttpResponse:
    mode = request.POST.get("mode", "")
    courier_id = None
    if mode.startswith("INTERNE:"):
        mode, courier_id = "INTERNE", _int(mode.split(":", 1)[1])
    try:
        delivery = services.assign(
            pk,
            request.user,
            mode=mode,
            courier_id=courier_id,
            yango_cost=_int(request.POST.get("yango_cost")),
            request=request,
        )
    except services.DeliveryError as exc:
        messages.error(request, str(exc))
    else:
        who = delivery.courier.get_full_name() if delivery.courier else delivery.get_mode_display()
        messages.success(request, f"#{delivery.order.short_number} confiée : {who}.")
    return redirect("orders:detail", pk=pk)


@permission_required("zone.operateur")
def cash_board(request: HttpRequest) -> HttpResponse:
    return render(
        request,
        "delivery/cash_board.html",
        {
            "board": services.cash_board(),
            "decisions": services.CLOSING_DECISIONS,
            **layout_context(request, nav_active="caisses"),
        },
    )


@require_POST
@permission_required("cash.deposit")
def deposit(request: HttpRequest) -> HttpResponse:
    try:
        services.record_deposit(
            _int(request.POST.get("courier")) or 0,
            _int(request.POST.get("amount")) or 0,
            request.user,
            request=request,
        )
    except services.DeliveryError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Dépôt enregistré.")
    return redirect("cash:board")


@require_POST
@permission_required("cash.close")
def validate_closing(request: HttpRequest, pk: int) -> HttpResponse:
    try:
        session = services.validate_cash_session(
            pk,
            request.user,
            decision=request.POST.get("decision", ""),
            comment=request.POST.get("comment", ""),
            request=request,
        )
    except services.DeliveryError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Clôture de {session.courier.get_full_name()} validée.")
    return redirect("cash:board")
