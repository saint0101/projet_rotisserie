"""Mode dégradé papier (T-60, EF-57) : panne, ressaisie des bons avec l'heure réelle."""

from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.accounts.middleware import workstation_of
from apps.accounts.permissions import permission_required
from apps.core.layout import layout_context
from apps.orders import services as order_services
from apps.orders.serializers import ReentryInputSerializer
from apps.orders.views import _entry_context, _first_error, _json_body

from . import services
from .models import Outage


@permission_required("orders.reenter")
def index(request: HttpRequest) -> HttpResponse:
    return render(
        request,
        "continuity/index.html",
        {
            "outage": services.current_outage(),
            "orders": services.reentered_today(),
            **layout_context(request, nav_active="ressaisie"),
        },
    )


@require_POST
@permission_required("orders.reenter")
def start(request: HttpRequest) -> HttpResponse:
    try:
        services.start_outage(request.user, cause=request.POST.get("cause", ""))
    except services.ContinuityError as exc:
        messages.error(request, str(exc))
    else:
        messages.warning(request, "Panne déclarée : passez au carnet de bons papier.")
    return redirect("continuity:index")


@require_POST
@permission_required("orders.reenter")
def end(request: HttpRequest) -> HttpResponse:
    try:
        services.end_outage(request.user)
    except services.ContinuityError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Panne terminée : ressaisissez maintenant chaque bon.")
    return redirect("continuity:index")


@permission_required("orders.reenter")
def entry(request: HttpRequest) -> HttpResponse:
    """Écran de saisie habituel, en mode ressaisie (heure du bon, bon déjà servi ou non)."""
    context: dict[str, Any] = _entry_context(request)
    context.update(
        reentry=True,
        outage=services.current_outage() or Outage.objects.first(),
        draft_key=f"tr-ressaisie-{request.user.pk}",
        **layout_context(request, nav_active="ressaisie"),
    )
    return render(
        request, "orders/entry.html", context | {"submit_url": reverse("continuity:submit")}
    )


@require_POST
@permission_required("orders.reenter")
def submit(request: HttpRequest) -> JsonResponse:
    serializer = ReentryInputSerializer(data=_json_body(request))
    if not serializer.is_valid():
        return JsonResponse({"ok": False, "error": _first_error(serializer.errors)}, status=400)
    data = dict(serializer.validated_data)
    try:
        order = services.reenter_order(
            request.user,
            data,
            declared_time=data.pop("declared_time"),
            served=data.pop("served") == "1",
            payment_reference=data.pop("payment_reference"),
            workstation=workstation_of(request),
            request=request,
        )
    except (services.ContinuityError, order_services.OrderInputError) as exc:
        message = getattr(exc, "message", str(exc))
        return JsonResponse(
            {"ok": False, "error": message, "field": getattr(exc, "field", "")}, status=400
        )
    messages.success(
        request,
        f"Bon ressaisi : commande #{order.short_number} ({order.get_status_display().lower()}).",
    )
    return JsonResponse(
        {
            "ok": True,
            "id": order.pk,
            "number": order.short_number,
            "url": reverse("orders:detail", args=[order.pk]),
            "redirect": reverse("continuity:index"),
        }
    )
