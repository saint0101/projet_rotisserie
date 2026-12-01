"""Mode dégradé papier (T-60, EF-57) : déclaration de panne et ressaisie des bons.

Pendant une panne, les commandes sont notées sur le carnet de bons. Au retour, chaque bon est
ressaisi avec l'heure écrite dessus : la commande porte la mention « ressaisie », l'heure
déclarée, la panne, et compte dans les KPI à cette heure-là (CDC §6.1).
Un bon déjà servi (livré ou remis pendant la panne) est encaissé puis clos directement ; sinon
il suit le circuit normal (cuisine, livraison).
"""

import datetime as dt
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.accounts.permissions import role_allows
from apps.orders import services as order_services
from apps.orders import transitions
from apps.orders.models import Order, OrderStatus
from apps.payments.models import PaymentStatus
from apps.payments.services import PaymentError, record_payment

from .models import Outage

FUTURE_TOLERANCE = dt.timedelta(minutes=5)


class ContinuityError(ValueError):
    """Action refusée ; le message est affichable tel quel."""


# ------------------------------------------------------------------ pannes
def current_outage() -> Outage | None:
    return Outage.objects.filter(ended_at__isnull=True).first()


def start_outage(actor: Any, *, cause: str = "", started_at: dt.datetime | None = None) -> Outage:
    if not role_allows(actor, "orders.reenter"):
        raise ContinuityError("Votre rôle ne permet pas de déclarer une panne.")
    if current_outage() is not None:
        raise ContinuityError("Une panne est déjà en cours.")
    return Outage.objects.create(
        started_at=started_at or timezone.now(), cause=cause.strip()[:120], reported_by=actor
    )


def end_outage(actor: Any) -> Outage:
    if not role_allows(actor, "orders.reenter"):
        raise ContinuityError("Votre rôle ne permet pas de clore une panne.")
    outage = current_outage()
    if outage is None:
        raise ContinuityError("Aucune panne en cours.")
    outage.ended_at = timezone.now()
    outage.save(update_fields=["ended_at", "updated_at"])
    return outage


# ------------------------------------------------------------------ ressaisie
def declared_moment(value: dt.time, now: dt.datetime | None = None) -> dt.datetime:
    """Heure écrite sur le bon → date et heure (aujourd'hui, ou hier si l'heure est à venir)."""
    now = timezone.localtime(now or timezone.now())
    moment = timezone.make_aware(dt.datetime.combine(now.date(), value))
    if moment > now + FUTURE_TOLERANCE:
        moment -= dt.timedelta(days=1)  # bon de la veille au soir
    return moment


def reenter_order(
    actor: Any,
    data: dict[str, Any],
    *,
    declared_time: dt.time,
    served: bool,
    payment_reference: str = "",
    workstation: Any = None,
    request: Any = None,
) -> Order:
    """Ressaisit un bon papier ; s'il a déjà été servi, l'encaisse et le clôt (« Livrée »)."""
    moment = declared_moment(declared_time)
    with transaction.atomic():
        order, created = order_services.create_order(
            actor, data, workstation=workstation, request=request, reentered_at=moment
        )
        if not created or not served:
            return order
        if order.payment_status != PaymentStatus.PAYE:
            method = data.get("payment_method") or ""
            if not method:
                raise ContinuityError("Bon déjà servi : indiquez comment il a été payé.")
            try:
                record_payment(
                    order.pk,
                    actor,
                    method=method,
                    reference=payment_reference,
                    request=request,
                    enforce_cash_rules=False,  # l'argent est déjà en caisse
                )
            except PaymentError as exc:
                raise ContinuityError(str(exc)) from exc
        try:
            return transitions.apply(
                order.pk, OrderStatus.LIVREE, actor, workstation=workstation, request=request
            )
        except transitions.TransitionError as exc:
            raise ContinuityError(str(exc)) from exc


def reentered_today() -> Any:
    return (
        Order.objects.filter(is_reentered=True, service_date=timezone.localdate())
        .select_related("channel", "outage")
        .order_by("declared_at")
    )
