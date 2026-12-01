"""Machine à états des commandes (CDC §5.2, EF-39, RG-08, T-31).

Tout changement de statut passe par `apply()` : table de transitions explicite, droits de la
matrice, motif obligatoire, conditions métier, horodatage écrit une seule fois (le trigger
PostgreSQL refuse toute réécriture), historique (OrderStatusEvent), audit des annulations,
tentatives de livraison et justificatif (phase 5), diffusion temps réel après le commit.

    Brouillon → Validée → En préparation → Prête → En livraison → Livrée
                  └──────────────(boisson)──↗   │         ├→ Échec → En livraison (nouvelle tentative)
                                             └→ Livrée (retrait, coursier plateforme)
    Bon papier ressaisi déjà servi (EF-57) : Validée → Livrée, heures d'étape inconnues.
    Annulée : avant préparation (opérateur, motif) ; après (gérant, ou opérateur + code du gérant).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role
from apps.accounts.permissions import PERMISSIONS, role_allows
from apps.audit.models import AuditAction
from apps.audit.services import record
from apps.core import realtime
from apps.payments.models import PaymentStatus
from apps.settings_app.models import DeliveryMode, Reason

from .models import Fulfillment, Order, OrderStatus, OrderStatusEvent

S = OrderStatus


class TransitionError(Exception):
    """Transition refusée ; le message est affichable tel quel à l'utilisateur."""


Guard = Callable[
    [Order], str | None
]  # renvoie un message d'erreur, ou None si la condition est remplie


# ------------------------------------------------------------------ conditions
def _only_items_without_preparation(order: Order) -> str | None:
    if order.lines.filter(product__needs_preparation=True).exists():
        return "Commencez d'abord la préparation (seules les boissons passent directement à « Prête »)."
    return None


def _delivery_mode_set(order: Order) -> str | None:
    if order.fulfillment != Fulfillment.LIVRAISON:
        return "Une commande à emporter se remet au client : elle ne part pas en livraison."
    delivery = getattr(order, "delivery", None)
    if delivery is None:
        return "Choisissez le mode de livraison avant le départ (EF-21)."
    if delivery.mode == DeliveryMode.COURSIER_PLATEFORME:
        return "Le coursier de la plateforme emporte la commande : utilisez « Remettre »."
    return None


def _payment_settled(order: Order) -> str | None:
    """EF-27 : pas de « Livrée » sans encaissement ou motif (payments.services)."""
    if order.payment_status == PaymentStatus.PAYE or order.payment_waiver_reason_id:
        return None
    return "Encaissez la commande (ou indiquez le motif) avant de la marquer livrée (EF-27)."


def _payment_allows_departure(order: Order) -> str | None:
    """RG-07 : ni payée ni éligible aux espèces → pas de départ."""
    from apps.payments.services import departure_payment_refusal

    return departure_payment_refusal(order)


def _courier_under_cash_cap(order: Order) -> str | None:
    """RG-07 : livreur au-delà du plafond d'espèces en poche → dépôt avant de repartir."""
    from apps.delivery.services import departure_refusal

    return departure_refusal(order)


def _handover_allowed(order: Order) -> str | None:
    delivery = getattr(order, "delivery", None)
    by_platform = delivery is not None and delivery.mode == DeliveryMode.COURSIER_PLATEFORME
    if order.fulfillment != Fulfillment.RETRAIT and not by_platform:
        return "Cette commande se livre : affectez un livreur puis marquez le départ."
    return _payment_settled(order)


def _departure_allowed(order: Order) -> str | None:
    return _delivery_mode_set(order)


# ------------------------------------------------------------------ table
@dataclass(frozen=True)
class Transition:
    name: str
    label: str
    sources: frozenset[str]
    target: str
    permission: str
    timestamp: str | None = None
    reason_kind: str | None = None
    guards: tuple[Guard, ...] = ()


TRANSITIONS: tuple[Transition, ...] = (
    Transition(
        "start",
        "Commencer",
        frozenset({S.VALIDEE}),
        S.EN_PREPARATION,
        "kitchen.progress",
        "prep_started_at",
    ),
    Transition(
        "finish", "Terminer", frozenset({S.EN_PREPARATION}), S.PRETE, "kitchen.progress", "ready_at"
    ),
    Transition(
        "finish_direct",
        "Terminer",
        frozenset({S.VALIDEE}),
        S.PRETE,
        "kitchen.progress",
        "ready_at",
        guards=(_only_items_without_preparation,),
    ),
    Transition(
        "depart",
        "Partie",
        frozenset({S.PRETE}),
        S.EN_LIVRAISON,
        "delivery.run",
        "departed_at",
        guards=(_departure_allowed, _payment_allows_departure, _courier_under_cash_cap),
    ),
    Transition(
        "handover",
        "Remettre",
        frozenset({S.PRETE}),
        S.LIVREE,
        "delivery.assign",
        "delivered_at",
        guards=(_handover_allowed,),
    ),
    Transition(
        "deliver",
        "Livrée",
        frozenset({S.EN_LIVRAISON}),
        S.LIVREE,
        "delivery.run",
        "delivered_at",
        guards=(_payment_settled,),
    ),
    Transition(
        "close_reentered",
        "Bon déjà servi",
        frozenset({S.VALIDEE}),
        S.LIVREE,
        "orders.reenter",
        "delivered_at",
        guards=(_payment_settled,),
    ),
    Transition(
        "fail",
        "Échec",
        frozenset({S.EN_LIVRAISON}),
        S.ECHEC,
        "delivery.run",
        reason_kind=Reason.Kind.DELIVERY_FAILURE,
    ),
    Transition(
        "retry",
        "Nouvelle tentative",
        frozenset({S.ECHEC}),
        S.EN_LIVRAISON,
        "delivery.assign",
        guards=(_departure_allowed, _payment_allows_departure, _courier_under_cash_cap),
    ),
    Transition(
        "cancel",
        "Annuler",
        frozenset({S.BROUILLON, S.VALIDEE}),
        S.ANNULEE,
        "orders.edit_before_prep",
        "cancelled_at",
        reason_kind=Reason.Kind.CANCELLATION,
    ),
    Transition(
        "cancel_late",
        "Annuler",
        frozenset({S.EN_PREPARATION, S.PRETE, S.ECHEC}),
        S.ANNULEE,
        "orders.cancel_after_prep",
        "cancelled_at",
        reason_kind=Reason.Kind.CANCELLATION,
    ),
)


def _applies(t: Transition, order: Order | None) -> bool:
    """« Bon déjà servi » n'existe que pour un bon papier ressaisi (EF-57)."""
    return t.name != "close_reentered" or (order is not None and order.is_reentered)


def find(source: str, target: str, order: Order | None = None) -> Transition | None:
    return next(
        (
            t
            for t in TRANSITIONS
            if source in t.sources and t.target == target and _applies(t, order)
        ),
        None,
    )


def available(order: Order, user: Any) -> list[Transition]:
    """Transitions proposées à cet utilisateur pour cette commande (boutons des écrans)."""
    return [
        t
        for t in TRANSITIONS
        if order.status in t.sources
        and _applies(t, order)
        and (role_allows(user, t.permission) or _code_allowed(user, t))
    ]


def _code_allowed(user: Any, transition: Transition) -> bool:
    """Action « CODE » de la matrice : autorisée à ce rôle avec le code du gérant."""
    return getattr(user, "role", None) in PERMISSIONS[transition.permission].with_manager_code


# ------------------------------------------------------------------ application
def apply(
    order_id: int,
    target: str,
    actor: Any,
    *,
    workstation: Any = None,
    reason: Reason | None = None,
    note: str = "",
    manager: Any = None,
    request: Any = None,
) -> Order:
    """Applique une transition ; lève TransitionError avec un message clair si elle est refusée.

    `manager` : gérant dont le code a été saisi sur le poste (actions « CODE » : annulation tardive).
    """
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)
        transition = find(order.status, target, order)
        if transition is None:
            raise TransitionError(
                f"Impossible de passer la commande #{order.short_number} de « {order.get_status_display()} » "
                f"à « {OrderStatus(target).label} »."
            )

        approved_by = None
        if not role_allows(actor, transition.permission):
            if not _code_allowed(actor, transition):
                raise TransitionError(
                    f"Votre rôle ne permet pas : {PERMISSIONS[transition.permission].label}."
                )
            if manager is None or manager.role != Role.GERANT or not manager.is_active:
                raise TransitionError("Cette action demande le code du gérant.")
            approved_by = manager

        if transition.reason_kind:
            if reason is None or reason.kind != transition.reason_kind:
                raise TransitionError("Le motif est obligatoire.")
            if reason.requires_note and not note.strip():
                raise TransitionError(f"Précisez le motif « {reason.label} ».")

        if getattr(actor, "role", "") == Role.LIVREUR and transition.permission == "delivery.run":
            delivery = getattr(order, "delivery", None)
            if delivery is not None and delivery.courier_id != actor.pk:
                raise TransitionError("Cette course ne vous est pas confiée.")

        for guard in transition.guards:
            if (message := guard(order)) is not None:
                raise TransitionError(message)

        now = timezone.now()
        previous = order.status
        update_fields = ["status", "updated_at"]
        if transition.timestamp and getattr(order, transition.timestamp) is None:
            setattr(order, transition.timestamp, now)
            update_fields.append(transition.timestamp)
        if transition.target == S.PRETE and order.prep_started_at is None:
            order.prep_started_at = now  # « t_fin (et t_début s'il manque) », CDC §5.2
            update_fields.append("prep_started_at")
        if transition.target == S.ANNULEE:
            order.cancellation_reason = reason
            order.cancellation_note = note[:200]
            order.cancelled_by = actor
            update_fields += ["cancellation_reason", "cancellation_note", "cancelled_by"]
        order.status = transition.target
        order.save(update_fields=update_fields)

        event_note = note
        if approved_by is not None:
            event_note = f"{note} · validé par le code de {approved_by.get_full_name()}".strip(" ·")
        OrderStatusEvent.objects.create(
            order=order,
            from_status=previous,
            to_status=transition.target,
            at=now,
            actor=actor,
            workstation=workstation,
            reason=reason,
            note=event_note[:200],
        )
        if transition.name in ("depart", "retry", "deliver", "fail"):
            from apps.delivery.services import on_transition

            on_transition(order, transition.name, actor, now, reason=reason, note=note)
        if transition.target == S.LIVREE:
            from apps.receipts.services import ensure_receipt

            ensure_receipt(order.pk)  # commandes plateformes et retraits payés (EF-32)
        if transition.target == S.ANNULEE:
            record(
                actor,
                AuditAction.CANCELLATION,
                order,
                request=request,
                before={"statut": OrderStatus(previous).label},
                after={"statut": "Annulée"},
                reason=f"{reason.label if reason else ''} {note}".strip()
                + (f" (code de {approved_by.get_full_name()})" if approved_by else ""),
            )
        realtime.broadcast(
            "order.status",
            order_id=order.pk,
            number=order.short_number,
            status=order.status,
            previous=previous,
            ready=order.status == S.PRETE,
            courier_id=getattr(getattr(order, "delivery", None), "courier_id", None),
        )
    return order
