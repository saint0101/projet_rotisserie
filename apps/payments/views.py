"""Encaissement au poste (T-38, T-39) : moyen, référence unique, espèces et monnaie à rendre."""

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import permission_required
from apps.core.layout import layout_context
from apps.orders.models import Order
from apps.settings_app.models import Reason

from . import services
from .models import METHODS_REQUIRING_REFERENCE, PaymentMethod

# Mobile money d'abord (RG-07), puis carte et espèces.
METHOD_ICONS = {
    PaymentMethod.WAVE: "smartphone",
    PaymentMethod.ORANGE_MONEY: "smartphone",
    PaymentMethod.MTN_MOMO: "smartphone",
    PaymentMethod.MOOV: "smartphone",
    PaymentMethod.CARTE: "credit-card",
    PaymentMethod.ESPECES: "banknote",
}
BANKNOTES = (5000, 10000, 20000)


def _int(value: str | None) -> int | None:
    digits = "".join(ch for ch in (value or "") if ch.isdigit())
    return int(digits) if digits else None


@permission_required("payments.record")
def collect(request: HttpRequest, pk: int) -> HttpResponse:
    order = get_object_or_404(
        Order.objects.select_related("channel", "delivery", "delivery__courier").prefetch_related(
            "lines", "payments"
        ),
        pk=pk,
    )
    selected = request.POST.get("method") or order.payment_method or ""
    if request.method == "POST":
        try:
            services.record_payment(
                order.pk,
                request.user,
                method=selected,
                reference=request.POST.get("reference", ""),
                cash_received=_int(request.POST.get("cash_received")),
                request=request,
            )
        except services.PaymentError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"#{order.short_number} : payée.")
            return redirect("orders:detail", pk=pk)
    return render(
        request,
        "payments/collect.html",
        {
            "order": order,
            "methods": [
                (m, METHOD_ICONS[m]) for m in METHOD_ICONS if not order.channel.is_platform
            ],
            "selected": selected,
            "needs_reference": sorted(METHODS_REQUIRING_REFERENCE),
            "cash_refused": services.cash_refusal(order),
            "banknotes": [b for b in BANKNOTES if b >= order.total][:2],
            "courier": order.delivery.courier
            if hasattr(order, "delivery") and order.status == "EN_LIVRAISON"
            else None,
            **layout_context(request, nav_active="suivi"),
        },
    )


@require_POST
@permission_required("payments.record")
def waive(request: HttpRequest, pk: int) -> HttpResponse:
    reason = Reason.objects.filter(
        pk=_int(request.POST.get("reason")) or 0, kind=Reason.Kind.PAYMENT_WAIVER
    ).first()
    try:
        services.waive_payment(
            pk, request.user, reason=reason, note=request.POST.get("note", ""), request=request
        )
    except services.PaymentError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Exception enregistrée : la commande peut être livrée.")
    return redirect("orders:detail", pk=pk)
