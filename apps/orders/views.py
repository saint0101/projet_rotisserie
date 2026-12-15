"""Poste de commande : saisie multicanal, suivi en direct, détail, annulation (T-16 à T-24, T-31),
livraison, encaissement et justificatif depuis le détail (T-32 à T-45)."""

import dataclasses
import json
from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.middleware import workstation_of
from apps.accounts.permissions import has_perm, permission_required
from apps.accounts.services import TooManyAttempts, check_manager_pin
from apps.catalog.services import menu_for_channel
from apps.core.layout import layout_context
from apps.delivery import services as delivery_services
from apps.delivery.models import Delivery
from apps.payments.models import PaymentMethod
from apps.payments.services import cash_refusal
from apps.receipts.models import Receipt
from apps.settings_app.models import BusinessSettings, Channel, DeliveryMode, Reason

from . import services, transitions
from .models import Order, OrderStatus
from .serializers import OrderInputSerializer, OrderUpdateSerializer

S = OrderStatus
ENTRY_PAYMENT_METHODS = [m for m in PaymentMethod if m != PaymentMethod.PLATEFORME]
BOARD_COLUMNS = [
    ("cours", "En cours", [S.VALIDEE, S.EN_PREPARATION]),
    ("pretes", "Prêtes", [S.PRETE]),
    ("parties", "Parties", [S.EN_LIVRAISON, S.ECHEC]),
]


# ------------------------------------------------------------------ suivi
def _board_context(request: HttpRequest) -> dict[str, Any]:
    today = timezone.localdate()
    orders = list(
        Order.objects.filter(service_date=today)
        .select_related("channel")
        .prefetch_related("lines")
        .order_by("validated_at")
    )
    channel = request.GET.get("canal", "")
    if channel:
        orders = [o for o in orders if o.channel.code == channel]
    columns = [
        (key, label, [o for o in orders if o.status in statuses])
        for key, label, statuses in BOARD_COLUMNS
    ]
    finished = [o for o in reversed(orders) if o.status in (S.LIVREE, S.ANNULEE)]
    return {
        "columns": columns,
        "finished": finished,
        "channels": Channel.objects.filter(is_active=True),
        "current_channel": channel,
    }


@permission_required("zone.operateur")
def home(request: HttpRequest) -> HttpResponse:
    """Suivi des commandes du jour par statut, mis à jour en direct, « Prête » sonore (écran 6)."""
    return render(
        request,
        "orders/board.html",
        {**_board_context(request), **layout_context(request, nav_active="suivi")},
    )


@permission_required("zone.operateur")
def board(request: HttpRequest) -> HttpResponse:
    return render(request, "orders/partials/board.html", _board_context(request))


# ------------------------------------------------------------------ saisie
def _entry_context(
    request: HttpRequest, *, initial: dict[str, Any] | None = None, order: Order | None = None
) -> dict[str, Any]:
    channels = list(Channel.objects.filter(is_active=True))
    default = channels[0] if channels else None
    current = order.channel if order else default
    user = request.user
    return {
        "channels": channels,
        "menu": (menu := menu_for_channel(current) if current else []),
        "menu_json": [dataclasses.asdict(item) for item in menu],
        "current_channel": current,
        "discount_reasons": Reason.objects.filter(kind=Reason.Kind.DISCOUNT, is_active=True),
        "payment_methods": ENTRY_PAYMENT_METHODS,
        "settings": BusinessSettings.load(),
        "initial_state": initial or {},
        "order": order,
        "draft_key": f"tr-brouillon-{user.pk}",
        "entry": True,
        **layout_context(request, nav_active="saisie"),
    }


@permission_required("orders.create")
def entry(request: HttpRequest) -> HttpResponse:
    """Écran de saisie multicanal (écrans 3 et 4 de la maquette)."""
    return render(request, "orders/entry.html", _entry_context(request))


@permission_required("orders.create")
def grid(request: HttpRequest) -> HttpResponse:
    """Grille d'articles au prix du canal choisi (RG-04), rechargée quand le canal change ou qu'un produit s'épuise."""
    channel = get_object_or_404(Channel, code=request.GET.get("channel", ""), is_active=True)
    menu = menu_for_channel(channel)
    return render(
        request,
        "orders/partials/grid.html",
        {
            "menu": menu,
            "menu_json": [dataclasses.asdict(item) for item in menu],
            "current_channel": channel,
        },
    )


def _json_body(request: HttpRequest) -> dict[str, Any]:
    try:
        data = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _first_error(errors: Any) -> str:
    if isinstance(errors, dict):
        for value in errors.values():
            return _first_error(value)
    if isinstance(errors, list) and errors:
        return _first_error(errors[0])
    return str(errors) if errors else "Saisie incomplète."


@require_POST
@permission_required("orders.create")
def preview(request: HttpRequest) -> HttpResponse:
    """Aperçu des montants (et récapitulatif à lire au client) calculé par le serveur."""
    body = _json_body(request)
    serializer = OrderInputSerializer(data=body)
    context: dict[str, Any] = {"recap": bool(body.get("recap"))}
    if not serializer.is_valid():
        context["error"] = _first_error(serializer.errors)
    else:
        try:
            exclude = body.get("order_id")
            data = serializer.validated_data
            if exclude:
                data = {**data, "channel": get_object_or_404(Order, pk=exclude).channel.code}
            context["pv"] = services.preview(
                request.user,
                data,
                exclude_order=exclude,
                reentry="declared_time" in body,  # écran de ressaisie (EF-57)
            )
            context["payment_label"] = (
                PaymentMethod(data["payment_method"]).label if data.get("payment_method") else ""
            )
            context["data"] = data
        except services.OrderInputError as exc:
            context["error"], context["field"] = exc.message, exc.field
    return render(request, "orders/partials/summary.html", context)


@require_POST
@permission_required("orders.create")
def submit(request: HttpRequest) -> JsonResponse:
    """Validation : renvoie {ok, number, url} ou {error, field}. Idempotent grâce à client_uuid (T-24)."""
    serializer = OrderInputSerializer(data=_json_body(request))
    if not serializer.is_valid():
        return JsonResponse({"ok": False, "error": _first_error(serializer.errors)}, status=400)
    try:
        order, created = services.create_order(
            request.user,
            serializer.validated_data,
            workstation=workstation_of(request),
            request=request,
        )
    except services.OrderInputError as exc:
        return JsonResponse({"ok": False, "error": exc.message, "field": exc.field}, status=400)
    return JsonResponse(
        {
            "ok": True,
            "created": created,
            "id": order.pk,
            "number": order.short_number,
            "url": reverse("orders:detail", args=[order.pk]),
        },
        status=201 if created else 200,
    )


@permission_required("orders.create")
def edit(request: HttpRequest, pk: int) -> HttpResponse:
    """Modification (EF-10) : l'écran de saisie est rechargé avec la commande."""
    order = get_object_or_404(
        Order.objects.select_related("channel", "customer").prefetch_related("lines__options"),
        pk=pk,
    )
    if order.status not in services.EDITABLE_BEFORE_PREP | services.EDITABLE_AFTER_PREP:
        messages.error(
            request, f"Une commande « {order.get_status_display()} » ne se modifie plus."
        )
        return redirect("orders:detail", pk=pk)
    initial = {
        "mode": "edit",
        "order_id": order.pk,
        "channel": order.channel.code,
        "fulfillment": order.fulfillment,
        "customer_id": order.customer_id,
        "phone": order.customer_phone,
        "address_id": order.address_id,
        "customer_name": order.customer_name,
        "note": order.note,
        "payment_method": order.payment_method,
        "platform_reference": order.platform_reference,
        "needs_manager": order.status in services.EDITABLE_AFTER_PREP,
        "lines": [
            {
                "product_id": line.product_id,
                "name": line.product_name,
                "quantity": line.quantity,
                "option_ids": [o.option_id for o in line.options.all()],
                "options_label": " · ".join(o.option_name for o in line.options.all()),
                "note": line.note,
            }
            for line in order.lines.all()
        ],
    }
    return render(
        request, "orders/entry.html", _entry_context(request, initial=initial, order=order)
    )


@require_POST
@permission_required("orders.create")
def submit_update(request: HttpRequest, pk: int) -> JsonResponse:
    serializer = OrderUpdateSerializer(data=_json_body(request))
    if not serializer.is_valid():
        return JsonResponse({"ok": False, "error": _first_error(serializer.errors)}, status=400)
    data = dict(serializer.validated_data)
    reason = data.pop("reason")
    try:
        order = services.update_order(
            request.user,
            pk,
            data,
            reason=reason,
            workstation=workstation_of(request),
            request=request,
        )
    except services.OrderInputError as exc:
        return JsonResponse({"ok": False, "error": exc.message, "field": exc.field}, status=400)
    return JsonResponse(
        {
            "ok": True,
            "id": order.pk,
            "number": order.short_number,
            "url": reverse("orders:detail", args=[order.pk]),
        }
    )


# ------------------------------------------------------------------ détail
@permission_required("zone.operateur")
def detail(request: HttpRequest, pk: int) -> HttpResponse:
    order = get_object_or_404(
        Order.objects.select_related(
            "channel",
            "customer",
            "delivery_zone",
            "discount_reason",
            "cancellation_reason",
            "payment_waiver_reason",
        ).prefetch_related(
            "lines__options",
            "events__actor",
            "events__workstation",
            "events__reason",
            "payments__received_by",
        ),
        pk=pk,
    )
    actions = transitions.available(order, request.user)
    delivery = (
        Delivery.objects.select_related("courier")
        .prefetch_related("attempts__courier", "attempts__failure_reason")
        .filter(order=order)
        .first()
    )
    receipt = Receipt.objects.filter(order=order).first()
    return render(
        request,
        "orders/detail.html",
        {
            "order": order,
            "actions": actions,
            "can_cancel": any(t.target == S.ANNULEE for t in actions),
            "cancel_needs_code": any(t.name == "cancel_late" for t in actions)
            and request.user.role != "GERANT",  # type: ignore[union-attr]
            "can_edit": order.status
            in services.EDITABLE_BEFORE_PREP | services.EDITABLE_AFTER_PREP,
            "cancel_reasons": Reason.objects.filter(kind=Reason.Kind.CANCELLATION, is_active=True),
            # Phase 5 : livraison, encaissement, justificatif
            "delivery": delivery,
            "delivery_actions": [t for t in actions if t.name in ("depart", "deliver", "retry")],
            "can_fail": any(t.name == "fail" for t in actions),
            "can_assign": order.fulfillment == "LIVRAISON"
            and order.status in delivery_services.ASSIGNABLE
            and has_perm(request.user, "delivery.assign"),
            "couriers": delivery_services.courier_choices()
            if order.status in delivery_services.ASSIGNABLE
            else [],
            "delivery_modes": DeliveryMode,
            "cash_refused": cash_refusal(order) if order.payment_status != "PAYE" else None,
            "failure_reasons": delivery_services.failure_reasons(),
            "waiver_reasons": Reason.objects.filter(
                kind=Reason.Kind.PAYMENT_WAIVER, is_active=True
            ),
            "receipt": receipt,
            # « Remettre » : retrait au comptoir ou remise au coursier de la plateforme seulement
            "can_handover": order.fulfillment == "RETRAIT"
            or (delivery is not None and delivery.mode == DeliveryMode.COURSIER_PLATEFORME),
            "can_waive": order.payment_status != "PAYE"
            and not order.payment_waiver_reason_id
            and order.status in (S.PRETE, S.EN_LIVRAISON, S.ECHEC),
            **layout_context(request, nav_active="suivi"),
        },
    )


@require_POST
@permission_required("zone.operateur")
def change_status(request: HttpRequest, pk: int) -> HttpResponse:
    """Changer le statut depuis le détail : annuler (motif, code du gérant après préparation),
    remettre, partir, livrer, échec (motif), nouvelle tentative."""
    target = request.POST.get("to", "")
    reason = Reason.objects.filter(pk=request.POST.get("reason") or 0).first()
    pin = request.POST.get("manager_pin", "")
    try:
        manager = check_manager_pin(pin, actor=request.user, request=request) if pin else None
    except TooManyAttempts as exc:
        messages.error(request, str(exc))
        return redirect("orders:detail", pk=pk)
    if pin and manager is None:
        messages.error(request, "Code du gérant incorrect.")
        return redirect("orders:detail", pk=pk)
    try:
        order = transitions.apply(
            pk,
            target,
            request.user,
            workstation=workstation_of(request),
            reason=reason,
            note=request.POST.get("note", ""),
            manager=manager,
            request=request,
        )
    except transitions.TransitionError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request, f"Commande #{order.short_number} : {order.get_status_display().lower()}."
        )
    return redirect("orders:detail", pk=pk)
