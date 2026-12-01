"""Encaissements notés à la main au lot 1 (T-38, T-39, EF-27, EF-28, RG-07, RG-15).

- `cash_refusal()` : la commande peut-elle être réglée en espèces ? (plafond par commande,
  nouveau client si le gérant l'exige, jamais pour une plateforme).
- `record_payment()` : confirme un paiement (référence unique pour le mobile money et la carte),
  passe la commande à « payé », émet le justificatif. Des espèces encaissées par un livreur
  entrent dans sa caisse.
- `waive_payment()` : motif « livrée sans encaissement » (EF-27), tracé dans l'audit.
"""

from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.accounts.permissions import role_allows
from apps.audit.models import AuditAction
from apps.audit.services import record
from apps.core import realtime
from apps.core.templatetags.ui import fcfa
from apps.orders.models import Fulfillment, Order, OrderStatus
from apps.settings_app.models import BusinessSettings, Reason

from .models import METHODS_REQUIRING_REFERENCE, Payment, PaymentMethod, PaymentStatus

S = OrderStatus


class PaymentError(ValueError):
    """Encaissement refusé ; le message est affichable tel quel."""


def normalize_reference(reference: str) -> str:
    return "".join(reference.split()).upper()


def is_new_customer(order: Order) -> bool:
    """Aucune autre commande non annulée pour ce client (RG-07, option du gérant)."""
    if order.customer_id is None:
        return False
    return not (
        Order.objects.filter(customer_id=order.customer_id)
        .exclude(pk=order.pk)
        .exclude(status=S.ANNULEE)
        .exists()
    )


def cash_refusal(order: Order, settings_: BusinessSettings | None = None) -> str | None:
    """Raison pour laquelle les espèces sont refusées, ou None si elles sont acceptées (RG-07)."""
    settings_ = settings_ or BusinessSettings.load()
    if order.channel.is_platform:
        return "Commande plateforme : payée sur la plateforme, jamais en espèces (RG-07)."
    if order.total > settings_.cash_cap_per_order:
        return (
            f"Au-delà de {fcfa(settings_.cash_cap_per_order)}, le paiement mobile est exigé "
            "avant le départ (RG-07)."
        )
    if (
        settings_.mobile_payment_required_for_new_customers
        and order.fulfillment == Fulfillment.LIVRAISON
        and is_new_customer(order)
    ):
        return "Nouveau client : paiement mobile exigé avant le départ (RG-07)."
    return None


def departure_payment_refusal(order: Order) -> str | None:
    """« Une commande ne part pas en livraison si elle n'est ni payée, ni éligible aux espèces. »"""
    if order.payment_status == PaymentStatus.PAYE or order.payment_waiver_reason_id:
        return None
    return cash_refusal(order)


def _courier_collecting(order: Order) -> Any:
    """Le livreur interne qui a la commande en main : ses espèces vont dans sa caisse."""
    delivery = getattr(order, "delivery", None)
    if order.status == S.EN_LIVRAISON and delivery is not None and delivery.courier_id:
        return delivery.courier
    return None


def record_payment(
    order_id: int,
    actor: Any,
    *,
    method: str,
    reference: str = "",
    cash_received: int | None = None,
    request: Any = None,
    enforce_cash_rules: bool = True,
) -> Payment:
    """Confirme l'encaissement complet d'une commande (EF-27, EF-28).

    Le livreur (rôle LIVREUR) encaisse à la porte ; l'opérateur et le gérant confirment au poste.
    `enforce_cash_rules=False` : bon papier ressaisi (EF-57), les espèces sont déjà en caisse.
    """
    from apps.delivery import services as delivery_services
    from apps.receipts.services import ensure_receipt

    courier_role = role_allows(actor, "payments.collect_cash")
    if not (role_allows(actor, "payments.record") or courier_role):
        raise PaymentError("Votre rôle ne permet pas de confirmer un paiement.")
    if method not in PaymentMethod.values:
        raise PaymentError("Choisissez un moyen de paiement.")
    reference = normalize_reference(reference)
    if method in METHODS_REQUIRING_REFERENCE and not reference:
        raise PaymentError("La référence de la transaction est obligatoire (EF-28).")
    if method not in METHODS_REQUIRING_REFERENCE:
        reference = ""

    with transaction.atomic():
        order = (
            Order.objects.select_for_update(of=("self",))
            .select_related("channel", "delivery", "delivery__courier")
            .get(pk=order_id)
        )
        if order.status in (S.BROUILLON, S.ANNULEE):
            raise PaymentError("Cette commande ne peut pas être encaissée.")
        if order.payment_status == PaymentStatus.PAYE:
            raise PaymentError(f"La commande #{order.short_number} est déjà payée.")
        if method == PaymentMethod.PLATEFORME and not order.channel.is_platform:
            raise PaymentError("« Plateforme » est réservé aux commandes Yango Food et Glovo.")
        if order.channel.is_platform and method != PaymentMethod.PLATEFORME:
            raise PaymentError("Une commande plateforme est payée sur la plateforme (RG-07).")

        collector = _courier_collecting(order)
        is_courier_only = courier_role and not role_allows(actor, "payments.record")
        if is_courier_only and (collector is None or collector.pk != actor.pk):
            raise PaymentError("Cette course ne vous est pas confiée.")

        note = ""
        if method == PaymentMethod.ESPECES:
            if enforce_cash_rules and (refusal := cash_refusal(order)) is not None:
                raise PaymentError(refusal)
            if cash_received is not None:
                if cash_received < order.total:
                    raise PaymentError("Montant reçu insuffisant.")
                if cash_received > order.total:
                    note = f"Reçu {fcfa(cash_received)}, rendu {fcfa(cash_received - order.total)}"
        if reference:
            used = Payment.objects.filter(reference=reference).select_related("order").first()
            if used is not None:
                raise PaymentError(
                    f"Cette référence a déjà servi (commande #{used.order.short_number}, "
                    f"{used.order.service_date:%d/%m}). RG-15."
                )

        session = None
        if method == PaymentMethod.ESPECES and collector is not None:
            session = delivery_services.open_cash_session(collector)
        try:
            with transaction.atomic():
                payment = Payment.objects.create(
                    order=order,
                    method=method,
                    amount=order.total,
                    reference=reference,
                    received_at=timezone.now(),
                    received_by=actor,
                    collected_by_courier=collector if session else None,
                    cash_session=session,
                    note=note,
                )
        except IntegrityError as exc:  # même référence saisie au même instant sur un autre poste
            raise PaymentError(
                "Cette référence de transaction a déjà été utilisée (RG-15)."
            ) from exc
        if session is not None:
            type(session).objects.filter(pk=session.pk).update(
                expected_amount=F("expected_amount") + payment.amount
            )

        order.payment_method = method
        order.payment_status = PaymentStatus.PAYE
        order.save(update_fields=["payment_method", "payment_status", "updated_at"])
        record(
            actor,
            AuditAction.PAYMENT,
            order,
            request=request,
            after={
                "moyen": payment.get_method_display(),
                "montant": payment.amount,
                "reference": reference,
                "livreur": str(collector) if session else "",
            },
        )
        ensure_receipt(order.pk)
        realtime.broadcast(
            "order.payment", order_id=order.pk, number=order.short_number, status=order.status
        )
    return payment


def waive_payment(
    order_id: int, actor: Any, *, reason: Reason | None, note: str = "", request: Any = None
) -> Order:
    """Autorise « Livrée » sans encaissement, avec un motif (EF-27). Tracé dans l'audit."""
    if not role_allows(actor, "payments.record"):
        raise PaymentError("Votre rôle ne permet pas cette exception.")
    if reason is None or reason.kind != Reason.Kind.PAYMENT_WAIVER:
        raise PaymentError("Le motif est obligatoire.")
    if reason.requires_note and not note.strip():
        raise PaymentError(f"Précisez le motif « {reason.label} ».")
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)
        if order.payment_status == PaymentStatus.PAYE:
            raise PaymentError("La commande est déjà payée.")
        if order.is_final:
            raise PaymentError("Commande terminée : plus d'exception possible.")
        order.payment_waiver_reason = reason
        order.save(update_fields=["payment_waiver_reason", "updated_at"])
        record(
            actor,
            AuditAction.PAYMENT,
            order,
            request=request,
            after={"statut": "Livrée sans encaissement autorisée", "montant": order.total},
            reason=f"{reason.label} {note}".strip(),
        )
    return order
