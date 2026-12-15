"""Saisie, validation et modification des commandes (T-16 à T-24).

Point d'entrée unique pour l'écran de saisie (HTMX) et l'API REST :
- `preview(actor, data)`       : montants, délai et avertissements, sans rien enregistrer ;
- `create_order(actor, data)`  : contrôle, numérote, enregistre et envoie en cuisine (idempotent) ;
- `update_order(...)`          : modification avec motif, selon le statut (EF-10, RG-08).
`data` est le dictionnaire validé par `serializers.OrderInputSerializer`.
"""

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Q as models_q
from django.utils import timezone

from apps.accounts.models import Role
from apps.accounts.permissions import PERMISSIONS, role_allows
from apps.accounts.services import TooManyAttempts, check_manager_pin
from apps.audit.models import AuditAction
from apps.audit.services import record
from apps.catalog.models import Option, Product
from apps.core import realtime
from apps.core.utils import service_date
from apps.customers.models import Address, Customer
from apps.delivery.models import Delivery
from apps.payments.models import Payment, PaymentMethod, PaymentStatus
from apps.settings_app.models import (
    BusinessSettings,
    Channel,
    DeliveryZone,
    OpeningHours,
    Reason,
)

from .models import (
    DailyCounter,
    Fulfillment,
    Order,
    OrderLine,
    OrderLineOption,
    OrderStatus,
    OrderStatusEvent,
)
from .pricing import Discount, DiscountKind, PricedLine, PricingError, Totals, compute_totals

S = OrderStatus
PLATFORM_TIME_TOLERANCE = dt.timedelta(minutes=5)
MAX_DAILY_NUMBER = 999


class OrderInputError(ValueError):
    """Saisie refusée ; `message` est affichable, `field` désigne la zone de l'écran concernée."""

    def __init__(self, message: str, field: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.field = field


# ------------------------------------------------------------------ lignes
@dataclass
class BuiltLine:
    product: Product
    quantity: int
    unit_price: int
    options: list[Option]
    note: str

    @property
    def options_unit_total(self) -> int:
        return sum(o.price_delta for o in self.options)

    @property
    def priced(self) -> PricedLine:
        return PricedLine(self.quantity, self.unit_price, self.options_unit_total)


def build_lines(channel: Channel, lines: list[dict[str, Any]]) -> list[BuiltLine]:
    """Lignes au prix du canal (RG-04) ; refuse produits ou options épuisés, options étrangères au produit."""
    if not lines:
        raise OrderInputError("Ajoutez au moins un article.", "lines")
    product_ids = {line["product_id"] for line in lines}
    products = {
        p.pk: p
        for p in Product.objects.filter(pk__in=product_ids).prefetch_related(
            "prices", "option_groups__options"
        )
    }
    built = []
    for line in lines:
        product = products.get(line["product_id"])
        if product is None or not product.is_active:
            raise OrderInputError(
                "Un article n'est plus au catalogue. Retirez-le du panier.", "lines"
            )
        if not product.is_available:
            raise OrderInputError(f"« {product.name} » est épuisé.", "lines")
        price = product.price_for(channel.price_list)
        if price is None:
            raise OrderInputError(
                f"« {product.name} » n'a pas de prix pour {channel.label}.", "lines"
            )
        allowed = {o.pk: o for g in product.option_groups.all() for o in g.options.all()}
        chosen = [allowed[i] for i in line.get("option_ids", []) if i in allowed]
        if len(chosen) != len(set(line.get("option_ids", []))):
            raise OrderInputError(f"Option invalide pour « {product.name} ».", "lines")
        for option in chosen:
            if not option.is_available:
                raise OrderInputError(f"« {option.name} » est épuisé ({product.name}).", "lines")
        for group in product.option_groups.all():
            in_group = [o for o in chosen if o.group_id == group.pk]
            if len(in_group) > group.max_choices:
                raise OrderInputError(
                    f"{group.name} : {group.max_choices} choix au plus ({product.name}).", "lines"
                )
            if group.is_required and not in_group:
                default = next(
                    (o for o in group.options.all() if o.is_default and o.is_available), None
                )
                if default is None:
                    raise OrderInputError(f"Choisissez : {group.name} ({product.name}).", "lines")
                chosen.append(default)
        built.append(
            BuiltLine(product, line["quantity"], price, chosen, line.get("note", "").strip())
        )
    return built


# --------------------------------------------------------------- livraison
@dataclass
class DeliveryTarget:
    zone: DeliveryZone | None = None
    address: Address | None = None
    neighborhood: str = ""
    details: str = ""
    landmark: str = ""


def resolve_delivery(
    channel: Channel, fulfillment: str, customer: Customer | None, address_id: int | None
) -> DeliveryTarget:
    if fulfillment == Fulfillment.RETRAIT or channel.is_platform:
        return DeliveryTarget()
    if customer is None:
        raise OrderInputError("Indiquez le client à livrer.", "customer")
    address = None
    if address_id:
        address = (
            customer.addresses.select_related("zone", "neighborhood").filter(pk=address_id).first()
        )
    if address is None:
        address = (
            customer.addresses.select_related("zone", "neighborhood")
            .order_by("-is_default")
            .first()
        )
    if address is None or address.zone is None:
        raise OrderInputError("Indiquez l'adresse et la zone de livraison du client.", "address")
    return DeliveryTarget(
        zone=address.zone,
        address=address,
        neighborhood=str(address.neighborhood or ""),
        details=address.details,
        landmark=address.landmark,
    )


def estimate_minutes(
    settings_: BusinessSettings, zone: DeliveryZone | None, *, exclude_order: int | None = None
) -> int:
    """RG-05 (HYPOTHESE Q-20) : attente en file + préparation standard + trajet de la zone."""
    queue = Order.objects.filter(status__in=[S.VALIDEE, S.EN_PREPARATION])
    if exclude_order:
        queue = queue.exclude(pk=exclude_order)
    waiting = queue.count() * settings_.minutes_per_queued_order
    return waiting + settings_.standard_prep_minutes + (zone.travel_minutes if zone else 0)


def opening_warning(moment: dt.datetime) -> str:
    local = timezone.localtime(moment)
    hours = OpeningHours.objects.filter(weekday=local.weekday()).first()
    if hours is None:
        return ""
    if not hours.is_open:
        return "Le restaurant est fermé aujourd'hui (horaires paramétrés)."
    if hours.opens_at and hours.closes_at and not hours.opens_at <= local.time() <= hours.closes_at:
        return f"Hors horaires d'ouverture ({hours.opens_at:%H:%M}-{hours.closes_at:%H:%M})."
    return ""


# ------------------------------------------------------------------ aperçu
@dataclass
class Preview:
    channel: Channel
    fulfillment: str
    customer: Customer | None
    lines: list[BuiltLine]
    totals: Totals
    delivery: DeliveryTarget
    estimated_minutes: int | None
    discount_reason: Reason | None = None
    discount_needs_manager: bool = False
    warnings: list[str] = field(default_factory=list)


def _customer(data: dict[str, Any]) -> Customer | None:
    customer_id = data.get("customer_id")
    if not customer_id:
        return None
    customer = Customer.objects.filter(pk=customer_id, is_anonymized=False).first()
    if customer is None:
        raise OrderInputError("Client introuvable.", "customer")
    return customer


def preview(
    actor: Any, data: dict[str, Any], *, exclude_order: int | None = None, reentry: bool = False
) -> Preview:
    """Tout le calcul, sans rien enregistrer : sert à l'écran (récapitulatif) et à create_order.

    `reentry` : bon papier ressaisi (EF-57) ; le paiement a déjà eu lieu, RG-07 ne s'applique pas.
    """
    settings_ = BusinessSettings.load()
    channel = Channel.objects.filter(code=data.get("channel"), is_active=True).first()
    if channel is None:
        raise OrderInputError("Choisissez le canal de la commande.", "channel")
    fulfillment = (
        Fulfillment.RETRAIT
        if channel.is_counter
        else data.get("fulfillment", Fulfillment.LIVRAISON)
    )
    if channel.is_platform:
        fulfillment = Fulfillment.LIVRAISON  # remise au coursier de la plateforme (RG-06)
    customer = _customer(data)
    if channel.code in ("TELEPHONE", "WHATSAPP") and customer is None:
        raise OrderInputError("Recherchez ou créez le client (numéro de téléphone).", "customer")

    lines = build_lines(channel, data.get("lines", []))
    delivery = resolve_delivery(channel, fulfillment, customer, data.get("address_id"))

    discount, reason, needs_manager = None, None, False
    if raw := data.get("discount"):
        reason = Reason.objects.filter(
            pk=raw.get("reason_id"), kind=Reason.Kind.DISCOUNT, is_active=True
        ).first()
        if reason is None:
            raise OrderInputError("Choisissez le motif de la remise (RG-14).", "discount")
        if reason.requires_note and not raw.get("note", "").strip():
            raise OrderInputError(f"Précisez le motif « {reason.label} ».", "discount")
        discount = Discount(DiscountKind(raw["kind"]), raw["value"])

    try:
        totals = compute_totals(
            [line.priced for line in lines],
            zone_fee=delivery.zone.fee if delivery.zone else 0,
            free_delivery_threshold=settings_.free_delivery_threshold,
            discount=discount,
        )
    except PricingError as exc:
        raise OrderInputError(str(exc), "discount" if discount else "lines") from exc

    if totals.discount_amount:
        needs_manager = (
            totals.discount_amount > settings_.discount_approval_threshold
            and not role_allows(actor, "orders.discount")
        )

    warnings = [w for w in [opening_warning(timezone.now())] if w]
    if delivery.zone and delivery.zone.is_out_of_zone:
        warnings.append("Adresse hors zone : livraison sur devis ou par coursier Yango (RG-02).")
    method = data.get("payment_method") or ""
    if method == PaymentMethod.ESPECES and not channel.is_platform and not reentry:
        if totals.total > settings_.cash_cap_per_order:
            raise OrderInputError(
                f"Au-delà de {settings_.cash_cap_per_order} F CFA, le paiement mobile est exigé (RG-07).",
                "payment",
            )
        is_new = customer is not None and not customer.orders.exclude(status=S.ANNULEE).exists()
        if (
            is_new
            and settings_.mobile_payment_required_for_new_customers
            and fulfillment == Fulfillment.LIVRAISON
        ):
            raise OrderInputError(
                "Nouveau client : paiement mobile exigé avant le départ (RG-07).", "payment"
            )

    estimate = estimate_minutes(settings_, delivery.zone, exclude_order=exclude_order)
    return Preview(
        channel,
        fulfillment,
        customer,
        lines,
        totals,
        delivery,
        estimate,
        reason,
        needs_manager,
        warnings,
    )


# ----------------------------------------------------------------- création
def next_daily_number(day: dt.date) -> int:
    """Numéro court du jour (RG-09, HYPOTHESE Q-27), sans doublon même avec deux postes simultanés."""
    counter, _ = DailyCounter.objects.select_for_update().get_or_create(service_date=day)
    if counter.last_number >= MAX_DAILY_NUMBER:
        raise OrderInputError("Plus de 999 commandes aujourd'hui : prévenez le gérant.")
    counter.last_number += 1
    counter.save(update_fields=["last_number"])
    return counter.last_number


def _platform_time(data: dict[str, Any], channel: Channel, now: dt.datetime) -> dt.datetime | None:
    """Heure plateforme du jour de `now` (heure de validation, ou heure déclarée d'un bon ressaisi)."""
    if not channel.is_platform:
        return None
    value: dt.time | None = data.get("platform_time")
    if not data.get("platform_reference", "").strip() or value is None:
        raise OrderInputError(
            f"Saisissez la référence et l'heure affichées par {channel.label} (EF-06).", "platform"
        )
    moment = timezone.make_aware(dt.datetime.combine(timezone.localdate(now), value))
    if moment > now + PLATFORM_TIME_TOLERANCE:
        moment -= dt.timedelta(days=1)  # commande passée avant minuit
    return moment


def _approve_discount(actor: Any, pv: Preview, data: dict[str, Any], request: Any = None) -> Any:
    if not pv.totals.discount_amount:
        return None
    if not pv.discount_needs_manager:
        return actor if getattr(actor, "role", None) == Role.GERANT else None
    if actor.role not in PERMISSIONS["orders.discount"].with_manager_code:
        raise OrderInputError("Votre rôle ne permet pas d'accorder une remise.", "discount")
    manager = _manager_from_pin(actor, data, request)
    if manager is None:
        raise OrderInputError(
            "Code du gérant incorrect : la remise n'est pas validée (RG-14).", "discount"
        )
    return manager


def _manager_from_pin(actor: Any, data: dict[str, Any], request: Any = None) -> Any:
    """Gérant dont le code a été saisi sur le poste (None si absent ou faux).

    À appeler hors de toute transaction : le blocage après 5 essais est tracé dans l'audit,
    qu'une annulation de la transaction effacerait."""
    pin = data.get("manager_pin") or ""
    if not pin:
        return None
    try:
        return check_manager_pin(pin, actor=actor, request=request)
    except TooManyAttempts as exc:
        raise OrderInputError(str(exc), "manager_pin") from exc


def create_order(
    actor: Any,
    data: dict[str, Any],
    *,
    workstation: Any = None,
    request: Any = None,
    reentered_at: dt.datetime | None = None,
) -> tuple[Order, bool]:
    """Enregistre et valide la commande. Renvoie (commande, créée ?).

    Idempotent (T-24) : un même `client_uuid` renvoyé après une coupure rend la commande déjà
    créée au lieu d'en créer une seconde.
    `reentered_at` : bon papier ressaisi après une panne (EF-57) ; la commande porte la mention
    « ressaisie », l'heure déclarée et la panne, et compte dans les KPI à cette heure-là.
    """
    client_uuid = data.get("client_uuid")
    if client_uuid and (existing := Order.objects.filter(client_uuid=client_uuid).first()):
        return existing, False
    pv = preview(actor, data, reentry=reentered_at is not None)
    now = timezone.now()
    platform_time = _platform_time(data, pv.channel, reentered_at or now)
    if reentered_at is not None and not role_allows(actor, "orders.reenter"):
        raise OrderInputError("Votre rôle ne permet pas de ressaisir des bons papier.")
    approved_by = _approve_discount(actor, pv, data, request)
    entry_seconds = max(0, min(int(data.get("entry_seconds") or 0), 3600))
    customer = pv.customer
    try:
        with transaction.atomic():
            day = service_date(reentered_at or now)
            order = Order.objects.create(
                client_uuid=client_uuid,
                service_date=day,
                daily_number=next_daily_number(day),
                channel=pv.channel,
                fulfillment=pv.fulfillment,
                customer=customer,
                customer_name=customer.name
                if customer
                else (data.get("customer_name") or "").strip()[:120],
                customer_phone=customer.primary_phone if customer else "",
                address=pv.delivery.address,
                delivery_zone=pv.delivery.zone,
                delivery_neighborhood=pv.delivery.neighborhood,
                delivery_details=pv.delivery.details,
                delivery_landmark=pv.delivery.landmark,
                status=S.VALIDEE,
                items_total=pv.totals.items_total,
                delivery_fee=pv.totals.delivery_fee,
                delivery_fee_waived=pv.totals.delivery_fee_waived,
                discount_amount=pv.totals.discount_amount,
                discount_reason=pv.discount_reason,
                discount_note=((data.get("discount") or {}).get("note") or "")[:200],
                discount_approved_by=approved_by,
                total=pv.totals.total,
                payment_method=PaymentMethod.PLATEFORME
                if pv.channel.is_platform
                else (data.get("payment_method") or ""),
                payment_status=PaymentStatus.PAYE
                if pv.channel.is_platform
                else PaymentStatus.A_PAYER,
                platform_reference=(data.get("platform_reference") or "").strip(),
                platform_time=platform_time,
                estimated_minutes=pv.estimated_minutes,
                note=(data.get("note") or "").strip(),
                created_by=actor,
                validated_by=actor,
                workstation=workstation,
                opened_at=now - dt.timedelta(seconds=entry_seconds),
                validated_at=now,
                is_reentered=reentered_at is not None,
                declared_at=reentered_at,
                outage=_outage_at(reentered_at) if reentered_at else None,
            )
            _save_lines(order, pv.lines)
            OrderStatusEvent.objects.bulk_create(
                [
                    OrderStatusEvent(
                        order=order,
                        to_status=S.BROUILLON,
                        at=order.opened_at,
                        actor=actor,
                        workstation=workstation,
                    ),
                    OrderStatusEvent(
                        order=order,
                        from_status=S.BROUILLON,
                        to_status=S.VALIDEE,
                        at=now,
                        actor=actor,
                        workstation=workstation,
                    ),
                ]
            )
            if pv.channel.is_platform:
                Payment.objects.create(
                    order=order,
                    method=PaymentMethod.PLATEFORME,
                    amount=order.total,
                    received_at=now,
                    received_by=actor,
                    note=f"Payé sur {pv.channel.label}",
                )
                if pv.channel.default_delivery_mode:
                    Delivery.objects.create(
                        order=order,
                        mode=pv.channel.default_delivery_mode,
                        assigned_at=now,
                        assigned_by=actor,
                    )
            if customer is not None:
                Customer.objects.filter(pk=customer.pk).update(last_order_at=now)
            if order.discount_amount:
                record(
                    actor,
                    AuditAction.DISCOUNT,
                    order,
                    request=request,
                    after={"remise": order.discount_amount, "motif": str(order.discount_reason)},
                    reason=f"Validée par {approved_by.get_full_name()}"
                    if approved_by
                    else "Sous le seuil",
                )
            realtime.broadcast(
                "order.validated",
                order_id=order.pk,
                number=order.short_number,
                status=order.status,
                channel=pv.channel.label,
                reentered=reentered_at is not None,
            )
    except IntegrityError as exc:
        if "uniq_order_platform_reference" in str(exc):
            raise OrderInputError(
                f"La référence {data.get('platform_reference')} a déjà été saisie pour {pv.channel.label} (EF-06).",
                "platform",
            ) from exc
        if client_uuid and (existing := Order.objects.filter(client_uuid=client_uuid).first()):
            return existing, False  # double envoi simultané
        raise
    return order, True


def _outage_at(moment: dt.datetime) -> Any:
    """Panne déclarée qui couvre l'heure du bon, sinon la dernière panne du jour (ou aucune)."""
    from apps.continuity.models import Outage

    covering = (
        Outage.objects.filter(started_at__lte=moment)
        .filter(models_q(ended_at__isnull=True) | models_q(ended_at__gte=moment))
        .first()
    )
    return covering or Outage.objects.filter(started_at__date=moment.date()).first()


def _save_lines(order: Order, lines: list[BuiltLine]) -> None:
    for position, line in enumerate(lines):
        saved = OrderLine.objects.create(
            order=order,
            product=line.product,
            product_name=line.product.kitchen_name,
            quantity=line.quantity,
            unit_price=line.unit_price,
            options_unit_total=line.options_unit_total,
            line_total=line.priced.total,
            note=line.note[:200],
            position=position,
        )
        OrderLineOption.objects.bulk_create(
            OrderLineOption(
                line=saved,
                option=o,
                group_name=o.group.name,
                option_name=o.name,
                price_delta=o.price_delta,
            )
            for o in line.options
        )


# -------------------------------------------------------------- modification
EDITABLE_BEFORE_PREP = frozenset({S.VALIDEE})
EDITABLE_AFTER_PREP = frozenset({S.EN_PREPARATION, S.PRETE})


def update_order(
    actor: Any,
    order_id: int,
    data: dict[str, Any],
    *,
    reason: str,
    manager: Any = None,
    workstation: Any = None,
    request: Any = None,
) -> Order:
    """Modifie articles, adresse, remise ou paiement prévu (EF-10, RG-08).

    Avant préparation : opérateur, motif obligatoire. Après le début : gérant (ou code du gérant),
    la cuisine est avertie. Le canal, le numéro et les horodatages ne changent jamais.
    """
    if not reason.strip():
        raise OrderInputError("Le motif de la modification est obligatoire (EF-10).", "reason")
    pin_manager = None if manager is not None else _manager_from_pin(actor, data, request)
    with transaction.atomic():
        order = Order.objects.select_for_update().select_related("channel").get(pk=order_id)
        if order.status in EDITABLE_BEFORE_PREP:
            needed = "orders.edit_before_prep"
        elif order.status in EDITABLE_AFTER_PREP:
            needed = "orders.cancel_after_prep"
        else:
            raise OrderInputError(
                f"Une commande « {order.get_status_display()} » ne se modifie plus."
            )
        approved_by = None
        if not role_allows(actor, needed):
            if getattr(actor, "role", None) not in PERMISSIONS[needed].with_manager_code:
                raise OrderInputError("Votre rôle ne permet pas de modifier cette commande.")
            approved_by = manager or pin_manager
            if approved_by is None:
                raise OrderInputError(
                    "La préparation a commencé : le code du gérant est demandé (RG-08).",
                    "manager_pin",
                )

        data = {**data, "channel": order.channel.code}
        pv = preview(actor, data, exclude_order=order.pk)
        before = _summary(order)
        order.lines.all().delete()
        _save_lines(order, pv.lines)
        order.fulfillment = pv.fulfillment
        order.address, order.delivery_zone = pv.delivery.address, pv.delivery.zone
        order.delivery_neighborhood, order.delivery_details = (
            pv.delivery.neighborhood,
            pv.delivery.details,
        )
        order.delivery_landmark = pv.delivery.landmark
        order.items_total, order.delivery_fee = pv.totals.items_total, pv.totals.delivery_fee
        order.delivery_fee_waived, order.discount_amount = (
            pv.totals.delivery_fee_waived,
            pv.totals.discount_amount,
        )
        order.discount_reason = pv.discount_reason
        order.total = pv.totals.total
        order.note = (data.get("note") or "").strip()
        if not order.channel.is_platform and data.get("payment_method") is not None:
            order.payment_method = data.get("payment_method") or ""
        order.save()
        after = _summary(order)
        record(
            actor,
            AuditAction.ORDER_UPDATE,
            order,
            before=before,
            after=after,
            request=request,
            reason=reason + (f" (code de {approved_by.get_full_name()})" if approved_by else ""),
        )
        realtime.broadcast(
            "order.updated", order_id=order.pk, number=order.short_number, status=order.status
        )
    return order


def _summary(order: Order) -> dict[str, Any]:
    return {
        "articles": " · ".join(
            f"{line.quantity} {line.product_name}" for line in order.lines.all()
        ),
        "total": order.total,
        "frais": order.delivery_fee,
        "remise": order.discount_amount,
        "adresse": order.delivery_neighborhood or order.delivery_details,
    }
