"""Livraison et caisse des livreurs (T-32 à T-36, EF-21 à EF-25, RG-06, RG-07).

- `assign()` : mode de livraison (livreur interne nommé, coursier Yango, coursier plateforme),
  obligatoire avant le départ ; changeable jusqu'au départ.
- Tentatives (Q-23) : `on_transition()` est appelé par la machine à états après chaque
  départ, livraison ou échec, dans la même transaction.
- `complete_delivery()` : le livreur encaisse (espèces ou mobile money) puis marque « Livrée ».
- Caisse : espèces encaissées par le livreur, dépôts en cours de service, plafond en poche,
  clôture en fin de service validée par le gérant (EF-25).
"""

import datetime as dt
from dataclasses import dataclass
from typing import Any

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from apps.accounts.models import Role
from apps.accounts.permissions import role_allows
from apps.audit.models import AuditAction
from apps.audit.services import record
from apps.core import realtime
from apps.core.templatetags.ui import fcfa
from apps.orders.models import Fulfillment, Order, OrderStatus
from apps.settings_app.models import BusinessSettings, DeliveryMode, Reason

from .models import CashDeposit, CashSession, Delivery, DeliveryAttempt

S = OrderStatus
User = get_user_model()

# Statuts où le mode et le livreur peuvent encore changer (avant le départ, ou après un échec).
ASSIGNABLE = frozenset({S.VALIDEE, S.EN_PREPARATION, S.PRETE, S.ECHEC})
ACTIVE_RUN = (S.VALIDEE, S.EN_PREPARATION, S.PRETE, S.EN_LIVRAISON, S.ECHEC)


class DeliveryError(ValueError):
    """Action refusée ; le message est affichable tel quel."""


# ------------------------------------------------------------------ livreurs
@dataclass
class CourierChoice:
    user: Any
    vehicle: str
    is_available: bool
    active_runs: int
    suggested: bool = False


def courier_choices() -> list[CourierChoice]:
    """Livreurs actifs avec leurs courses en cours ; suggestion = disponible et le moins chargé (EF-22).

    Le choix final reste manuel.
    """
    couriers = (
        User.objects.filter(role=Role.LIVREUR, is_active=True)
        .select_related("courier_profile")
        .annotate(
            active_runs=Count(
                "deliveries",
                filter=Q(deliveries__order__status__in=[S.PRETE, S.EN_LIVRAISON]),
            )
        )
        .order_by("first_name", "username")
    )
    choices = []
    for user in couriers:
        profile = getattr(user, "courier_profile", None)
        choices.append(
            CourierChoice(
                user=user,
                vehicle=profile.vehicle if profile else "",
                is_available=profile.is_available if profile else True,
                active_runs=user.active_runs,
            )
        )
    available = [c for c in choices if c.is_available]
    if available:
        min(available, key=lambda c: c.active_runs).suggested = True
    return choices


def assign(
    order_id: int,
    actor: Any,
    *,
    mode: str,
    courier_id: int | None = None,
    yango_cost: int | None = None,
    request: Any = None,
) -> Delivery:
    """Choisit le mode de livraison et, pour un livreur interne, la personne (EF-21, RG-06)."""
    if not role_allows(actor, "delivery.assign"):
        raise DeliveryError("Votre rôle ne permet pas d'affecter une livraison.")
    if mode not in DeliveryMode.values:
        raise DeliveryError("Choisissez le mode de livraison.")
    with transaction.atomic():
        order = Order.objects.select_for_update().select_related("channel").get(pk=order_id)
        if order.fulfillment != Fulfillment.LIVRAISON:
            raise DeliveryError("Commande à emporter : pas de livraison.")
        if order.status not in ASSIGNABLE:
            raise DeliveryError("La commande est déjà partie : le livreur ne peut plus changer.")
        if mode == DeliveryMode.COURSIER_PLATEFORME and not order.channel.is_platform:
            raise DeliveryError(
                "Le coursier de la plateforme ne sert qu'aux commandes Yango Food et Glovo."
            )
        courier = None
        if mode == DeliveryMode.INTERNE:
            courier = User.objects.filter(
                pk=courier_id or 0, role=Role.LIVREUR, is_active=True
            ).first()
            if courier is None:
                raise DeliveryError("Choisissez le livreur interne.")
        if yango_cost is not None and yango_cost < 0:
            raise DeliveryError("Le coût de la course doit être positif.")
        delivery, _ = Delivery.objects.update_or_create(
            order=order,
            defaults={
                "mode": mode,
                "courier": courier,
                "yango_cost": yango_cost if mode == DeliveryMode.COURSIER_YANGO else None,
                "assigned_at": timezone.now(),
                "assigned_by": actor,
            },
        )
        realtime.broadcast(
            "order.assigned",
            order_id=order.pk,
            number=order.short_number,
            status=order.status,
            courier_id=courier.pk if courier else None,
        )
    return delivery


# ------------------------------------------------------------------ tentatives (Q-23)
def on_transition(order: Order, name: str, actor: Any, now: dt.datetime, **extra: Any) -> None:
    """Appelé par orders.transitions.apply() dans la transaction du changement de statut."""
    delivery = Delivery.objects.filter(order=order).first()
    if delivery is None:
        return
    if name in ("depart", "retry"):
        number = delivery.attempts.count() + 1
        DeliveryAttempt.objects.create(
            delivery=delivery,
            number=number,
            courier=delivery.courier,
            departed_at=now,
        )
        return
    attempt = delivery.attempts.filter(outcome=DeliveryAttempt.Outcome.EN_COURS).last()
    if attempt is None:
        return
    if name == "deliver":
        attempt.outcome = DeliveryAttempt.Outcome.LIVREE
    elif name == "fail":
        attempt.outcome = DeliveryAttempt.Outcome.ECHEC
        attempt.failure_reason = extra.get("reason")
        attempt.note = (extra.get("note") or "")[:200]
    else:
        return
    attempt.ended_at = now
    attempt.save()


def departure_refusal(order: Order) -> str | None:
    """Plafond d'espèces en poche du livreur (RG-07) : au-delà, dépôt avant de repartir."""
    delivery = getattr(order, "delivery", None)
    if delivery is None or delivery.courier_id is None:
        return None
    cash = cash_position(delivery.courier)
    if cash.over_cap:
        return (
            f"{delivery.courier.get_full_name()} a {fcfa(cash.pocket)} en poche (plafond "
            f"{fcfa(cash.cap)}) : dépôt d'au moins {fcfa(cash.excess)} à la caisse "
            "avant de repartir (RG-07)."
        )
    return None


def complete_delivery(
    order_id: int,
    actor: Any,
    *,
    method: str = "",
    reference: str = "",
    cash_received: int | None = None,
    request: Any = None,
) -> Order:
    """« Livrée » en 1 clic (EF-23) ; si la commande est à payer, l'encaissement se fait d'abord."""
    from apps.orders import transitions
    from apps.payments.models import PaymentStatus
    from apps.payments.services import record_payment

    with transaction.atomic():
        order = Order.objects.select_related("delivery").get(pk=order_id)
        _check_run_owner(order, actor)
        if (
            method
            and order.payment_status != PaymentStatus.PAYE
            and not order.payment_waiver_reason_id
        ):
            record_payment(
                order.pk,
                actor,
                method=method,
                reference=reference,
                cash_received=cash_received,
                request=request,
            )
        return transitions.apply(order.pk, S.LIVREE, actor, request=request)


def _check_run_owner(order: Order, actor: Any) -> None:
    """Un livreur n'agit que sur ses courses ; l'opérateur et le gérant sur toutes."""
    if getattr(actor, "role", "") != Role.LIVREUR:
        return
    delivery = getattr(order, "delivery", None)
    if delivery is None or delivery.courier_id != actor.pk:
        raise DeliveryError("Cette course ne vous est pas confiée.")


def runs_for(courier: Any, day: dt.date | None = None) -> dict[str, list[Order]]:
    """Courses du livreur pour l'écran « Mes courses », regroupées par étape."""
    day = day or timezone.localdate()
    orders = (
        Order.objects.filter(delivery__courier=courier)
        .filter(Q(status__in=ACTIVE_RUN) | Q(service_date=day))
        .exclude(status=S.BROUILLON)
        .select_related("channel", "delivery_zone", "delivery")
        .prefetch_related("lines__options")
        .order_by("validated_at")
    )
    groups: dict[str, list[Order]] = {"ready": [], "out": [], "failed": [], "soon": [], "done": []}
    for order in orders:
        key = {
            S.PRETE: "ready",
            S.EN_LIVRAISON: "out",
            S.ECHEC: "failed",
            S.VALIDEE: "soon",
            S.EN_PREPARATION: "soon",
        }.get(OrderStatus(order.status), "done")
        groups[key].append(order)
    return groups


# ------------------------------------------------------------------ caisse (EF-25, RG-07)
def open_cash_session(courier: Any) -> CashSession:
    """Caisse ouverte du livreur, créée au 1er encaissement en espèces du service."""
    session = (
        CashSession.objects.select_for_update()
        .filter(courier=courier, status=CashSession.Status.OUVERTE)
        .first()
    )
    if session is None:
        session = CashSession.objects.create(courier=courier, opened_at=timezone.now())
    return session


@dataclass
class CashPosition:
    session: CashSession | None
    collected: int
    deposited: int
    cap: int

    @property
    def pocket(self) -> int:
        return self.collected - self.deposited

    @property
    def over_cap(self) -> bool:
        return self.pocket > self.cap

    @property
    def excess(self) -> int:
        """Dépôt minimal pour repasser sous le plafond."""
        return max(0, self.pocket - self.cap)

    @property
    def near_cap(self) -> bool:
        return not self.over_cap and self.cap > 0 and self.pocket * 100 >= self.cap * 80

    @property
    def percent(self) -> int:
        return min(100, self.pocket * 100 // self.cap) if self.cap else 0


def cash_position(courier: Any) -> CashPosition:
    """Espèces encaissées, déjà déposées et en poche sur la caisse ouverte du livreur."""
    cap = BusinessSettings.load().courier_cash_cap
    session = CashSession.objects.filter(courier=courier, status=CashSession.Status.OUVERTE).first()
    if session is None:
        return CashPosition(None, 0, 0, cap)
    deposited = session.deposits.aggregate(total=Sum("amount"))["total"] or 0
    return CashPosition(session, session.expected_amount, deposited, cap)


def cash_to_collect(courier: Any) -> int:
    """Montant encore à encaisser sur les courses en cours (commandes à payer)."""
    from apps.payments.models import PaymentStatus

    return (
        Order.objects.filter(
            delivery__courier=courier,
            status__in=[S.PRETE, S.EN_LIVRAISON],
            payment_status=PaymentStatus.A_PAYER,
            payment_waiver_reason__isnull=True,
        ).aggregate(total=Sum("total"))["total"]
        or 0
    )


def record_deposit(courier_id: int, amount: int, actor: Any, *, request: Any = None) -> CashDeposit:
    """Dépôt d'espèces à la caisse en cours de service, reçu par l'opérateur ou le gérant (RG-07)."""
    if not role_allows(actor, "cash.deposit"):
        raise DeliveryError("Votre rôle ne permet pas de recevoir un dépôt.")
    if amount <= 0:
        raise DeliveryError("Indiquez le montant déposé.")
    with transaction.atomic():
        session = (
            CashSession.objects.select_for_update()
            .select_related("courier")
            .filter(courier_id=courier_id, status=CashSession.Status.OUVERTE)
            .first()
        )
        if session is None:
            raise DeliveryError("Ce livreur n'a pas d'espèces en caisse.")
        position = cash_position(session.courier)
        if amount > position.pocket:
            raise DeliveryError(
                f"Plus que les espèces en poche ({fcfa(position.pocket)}) : vérifiez le montant."
            )
        deposit = CashDeposit.objects.create(
            session=session, amount=amount, received_at=timezone.now(), received_by=actor
        )
        CashSession.objects.filter(pk=session.pk).update(
            remitted_amount=F("remitted_amount") + amount
        )
        record(
            actor,
            AuditAction.CASH_CLOSING,
            session,
            request=request,
            after={"depot": amount, "livreur": str(session.courier)},
            reason="Dépôt en cours de service",
        )
        realtime.broadcast("cash.deposit", groups=(realtime.OPERATORS, realtime.COURIERS))
    return deposit


def close_cash_session(courier: Any, remitted: int, *, request: Any = None) -> CashSession:
    """Fin de service : le livreur remet ses espèces ; la caisse attend la validation du gérant."""
    if remitted < 0:
        raise DeliveryError("Le montant remis ne peut pas être négatif.")
    with transaction.atomic():
        out = Order.objects.filter(delivery__courier=courier, status=S.EN_LIVRAISON).count()
        if out:
            raise DeliveryError(
                f"Il vous reste {out} course{'s' if out > 1 else ''} en livraison : "
                "terminez-les avant de clôturer."
            )
        session = open_cash_session(courier)  # caisse vide : clôture possible à 0
        session.refresh_from_db()
        session.remitted_amount += remitted
        session.status = CashSession.Status.A_VALIDER
        session.closed_at = timezone.now()
        session.save(update_fields=["remitted_amount", "status", "closed_at", "updated_at"])
        record(
            courier,
            AuditAction.CASH_CLOSING,
            session,
            request=request,
            after={
                "attendues": session.expected_amount,
                "remises": session.remitted_amount,
                "ecart": session.difference,
            },
            reason="Clôture demandée par le livreur",
        )
        realtime.broadcast("cash.closing", groups=(realtime.OPERATORS,))
    return session


CLOSING_DECISIONS = (
    "Erreur de monnaie acceptée",
    "À rembourser par le livreur",
    "Recompté : erreur de saisie",
)


def validate_cash_session(
    session_id: int, manager: Any, *, decision: str = "", comment: str = "", request: Any = None
) -> CashSession:
    """Le gérant valide la clôture ; un écart exige une décision (EF-25)."""
    if not role_allows(manager, "cash.close"):
        raise DeliveryError("Seul le gérant valide la clôture d'une caisse.")
    with transaction.atomic():
        session = (
            CashSession.objects.select_for_update().select_related("courier").get(pk=session_id)
        )
        if session.status != CashSession.Status.A_VALIDER:
            raise DeliveryError("Cette caisse n'attend pas de validation.")
        if session.difference and not decision.strip():
            raise DeliveryError("Écart constaté : indiquez la décision.")
        session.status = CashSession.Status.CLOTUREE
        session.validated_by = manager
        session.validated_at = timezone.now()
        session.note = " · ".join(x for x in (decision.strip(), comment.strip()) if x)[:500]
        session.save(update_fields=["status", "validated_by", "validated_at", "note", "updated_at"])
        record(
            manager,
            AuditAction.CASH_CLOSING,
            session,
            request=request,
            after={
                "livreur": str(session.courier),
                "attendues": session.expected_amount,
                "remises": session.remitted_amount,
                "ecart": session.difference,
            },
            reason=session.note or "Clôture validée sans écart",
        )
    return session


def cash_board() -> list[dict[str, Any]]:
    """Écran « Caisses livreurs » : une carte par livreur (ouverte, à valider, dernière clôture)."""
    cap = BusinessSettings.load().courier_cash_cap
    today = timezone.localdate()
    couriers = User.objects.filter(role=Role.LIVREUR, is_active=True).select_related(
        "courier_profile"
    )
    sessions = (
        CashSession.objects.filter(courier__in=couriers)
        .filter(
            Q(status__in=[CashSession.Status.OUVERTE, CashSession.Status.A_VALIDER])
            | Q(closed_at__date=today)
        )
        .annotate(deposited=Sum("deposits__amount"))
        .prefetch_related("payments__order", "deposits")
        .order_by("opened_at")
    )
    by_courier: dict[int, list[CashSession]] = {}
    for session in sessions:
        by_courier.setdefault(session.courier_id, []).append(session)
    out_counts = dict(
        Order.objects.filter(status=S.EN_LIVRAISON, delivery__courier__in=couriers)
        .values_list("delivery__courier")
        .annotate(n=Count("id"))
    )
    board = []
    for courier in couriers:
        mine = by_courier.get(courier.pk, [])
        current = next((s for s in mine if s.status == CashSession.Status.OUVERTE), None)
        pending = [s for s in mine if s.status == CashSession.Status.A_VALIDER]
        closed = [s for s in mine if s.status == CashSession.Status.CLOTUREE]
        deposited = (getattr(current, "deposited", 0) or 0) if current else 0  # annotation
        collected = current.expected_amount if current else 0
        profile = getattr(courier, "courier_profile", None)
        board.append(
            {
                "courier": courier,
                "vehicle": profile.vehicle if profile else "",
                "cap": cap,
                "current": current,
                "collected": collected,
                "deposited": deposited,
                "pocket": collected - deposited,
                "over_cap": collected - deposited > cap,
                "pending": pending,
                "closed": closed,
                "out": out_counts.get(courier.pk, 0),
            }
        )
    return board


def failure_reasons() -> Any:
    return Reason.objects.filter(kind=Reason.Kind.DELIVERY_FAILURE, is_active=True)
