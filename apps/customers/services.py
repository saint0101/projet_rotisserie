"""Règles métier des clients (EF-03, EF-04, EF-12, ENF-12, T-13 à T-15).

- Recherche instantanée sur les 10 chiffres (index unique) et suggestions dès 4 chiffres
  (index « commence par »).
- Création rapide en 2 champs : nom et quartier (EF-03).
- « Même commande » : lignes de la dernière commande, prêtes à remplir le panier (EF-04).
- Consentement daté et tracé ; droit d'accès (export) et d'effacement (anonymisation).
"""

from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from django.db.models import Avg, Count, Prefetch, Q
from django.http import HttpRequest
from django.utils import timezone

from apps.audit.models import AuditAction
from apps.audit.services import changes, json_value, record, snapshot
from apps.core.utils import normalize_phone
from apps.settings_app.models import DeliveryZone, Neighborhood

from .models import Address, Customer, CustomerPhone

SUGGEST_MIN_DIGITS = 4
SUGGEST_LIMIT = 5
LOYAL_ORDER_COUNT = 10
ANONYMIZED_NAME = "Client anonymisé"


class CustomerError(ValueError):
    pass


# ----------------------------------------------------------------- recherche
def _with_details(qs: Any) -> Any:
    return qs.prefetch_related(
        "phones",
        Prefetch("addresses", queryset=Address.objects.select_related("neighborhood", "zone")),
    )


def find_by_phone(raw: str) -> Customer | None:
    """Fiche du client pour un numéro complet (10 chiffres), ou None (EF-03 : < 1 s)."""
    number = normalize_phone(raw)
    if len(number) != 10:
        return None
    return _with_details(Customer.objects.filter(is_anonymized=False).by_phone(number)).first()


def suggest_by_phone(raw: str) -> list[Customer]:
    """Clients dont un numéro commence par les chiffres saisis (dès 4 chiffres)."""
    prefix = normalize_phone(raw)
    if not SUGGEST_MIN_DIGITS <= len(prefix) < 10:
        return []
    return list(
        _with_details(
            Customer.objects.filter(
                is_anonymized=False, phones__number__startswith=prefix
            ).distinct()
        ).order_by("-last_order_at", "name")[:SUGGEST_LIMIT]
    )


def resolve_neighborhood(name: str) -> Neighborhood | None:
    name = name.strip()
    return (
        Neighborhood.objects.select_related("zone").filter(name__iexact=name).first()
        if name
        else None
    )


# ------------------------------------------------------------------ création
@transaction.atomic
def quick_create(
    actor: Any,
    *,
    phone: str,
    name: str,
    neighborhood: str,
    zone: DeliveryZone | None = None,
    landmark: str = "",
    request: HttpRequest | None = None,
) -> Customer:
    """Nouveau client en 2 champs (EF-03). Quartier inconnu : on garde le texte et la zone choisie."""
    number = normalize_phone(phone)
    if len(number) != 10:
        raise CustomerError("Le numéro doit comporter 10 chiffres.")
    if CustomerPhone.objects.filter(number=number).exists():
        raise CustomerError("Ce numéro appartient déjà à un client.")
    known = resolve_neighborhood(neighborhood)
    if known is None and zone is None:
        raise CustomerError("Quartier inconnu : choisissez la zone de livraison.")
    customer = Customer.objects.create(name=name.strip())
    CustomerPhone.objects.create(customer=customer, number=number, is_primary=True)
    Address.objects.create(
        customer=customer,
        label="Domicile",
        neighborhood=known,
        zone=known.zone if known else zone,
        details="" if known else neighborhood.strip(),
        landmark=landmark.strip(),
        is_default=True,
    )
    record(
        actor,
        AuditAction.CUSTOMER_CHANGE,
        customer,
        reason="Création rapide",
        after={"nom": customer.name, "quartier": neighborhood.strip()},
        request=request,
    )
    return customer


# ------------------------------------------------------------------- fiche
@dataclass
class CustomerStats:
    order_count: int
    average_basket: int | None
    last_order_at: Any


def stats(customer: Customer) -> CustomerStats:
    from apps.orders.models import OrderStatus

    data = customer.orders.exclude(
        status__in=[OrderStatus.BROUILLON, OrderStatus.ANNULEE]
    ).aggregate(n=Count("pk"), avg=Avg("total", filter=Q(status=OrderStatus.LIVREE)))
    return CustomerStats(
        data["n"], round(data["avg"]) if data["avg"] else None, customer.last_order_at
    )


@transaction.atomic
def update_customer(
    actor: Any, customer: Customer, data: dict[str, Any], *, request: HttpRequest | None = None
) -> None:
    before = snapshot(customer, ("name", "notes"))
    customer.name = data["name"]
    customer.notes = data.get("notes", "")
    customer.save(update_fields=["name", "notes", "updated_at"])
    old, new = changes(before, snapshot(customer, ("name", "notes")))
    if new:
        record(actor, AuditAction.CUSTOMER_CHANGE, customer, before=old, after=new, request=request)


@transaction.atomic
def add_phone(
    actor: Any, customer: Customer, raw: str, *, request: HttpRequest | None = None
) -> CustomerPhone:
    number = normalize_phone(raw)
    if len(number) != 10:
        raise CustomerError("Le numéro doit comporter 10 chiffres.")
    owner = CustomerPhone.objects.filter(number=number).select_related("customer").first()
    if owner is not None:
        raise CustomerError(f"Ce numéro appartient déjà à {owner.customer.name}.")
    phone = CustomerPhone.objects.create(
        customer=customer, number=number, is_primary=not customer.phones.exists()
    )
    record(
        actor,
        AuditAction.CUSTOMER_CHANGE,
        customer,
        after={"téléphone ajouté": number},
        request=request,
    )
    return phone


@transaction.atomic
def remove_phone(actor: Any, phone: CustomerPhone, *, request: HttpRequest | None = None) -> None:
    customer = phone.customer
    if customer.phones.count() <= 1:
        raise CustomerError("Un client garde au moins un numéro.")
    was_primary = phone.is_primary
    phone.delete()
    if was_primary:
        CustomerPhone.objects.filter(pk=customer.phones.order_by("pk").values("pk")[:1]).update(
            is_primary=True
        )
    record(
        actor,
        AuditAction.CUSTOMER_CHANGE,
        customer,
        before={"téléphone retiré": phone.number},
        request=request,
    )


@transaction.atomic
def set_primary_phone(actor: Any, phone: CustomerPhone) -> None:
    phone.customer.phones.update(is_primary=False)
    phone.is_primary = True
    phone.save(update_fields=["is_primary", "updated_at"])


@transaction.atomic
def save_address(actor: Any, address: Address, *, request: HttpRequest | None = None) -> Address:
    created = address.pk is None
    if address.neighborhood is not None:
        address.zone = address.neighborhood.zone
    if address.is_default or not address.customer.addresses.exclude(pk=address.pk).exists():
        address.customer.addresses.exclude(pk=address.pk).update(is_default=False)
        address.is_default = True
    address.save()
    record(
        actor,
        AuditAction.CUSTOMER_CHANGE,
        address.customer,
        reason="Adresse ajoutée" if created else "Adresse modifiée",
        after={"adresse": str(address)},
        request=request,
    )
    return address


@transaction.atomic
def delete_address(actor: Any, address: Address, *, request: HttpRequest | None = None) -> None:
    customer = address.customer
    was_default = address.is_default
    label = str(address)
    address.delete()  # les commandes gardent leur copie de l'adresse
    if was_default:
        first = customer.addresses.order_by("-updated_at").first()
        if first:
            first.is_default = True
            first.save(update_fields=["is_default", "updated_at"])
    record(
        actor,
        AuditAction.CUSTOMER_CHANGE,
        customer,
        before={"adresse retirée": label},
        request=request,
    )


@transaction.atomic
def set_consent(
    actor: Any, customer: Customer, consent: bool, *, request: HttpRequest | None = None
) -> None:
    """Consentement aux messages commerciaux : oui/non, daté, tracé (EF-12, ENF-12)."""
    if customer.marketing_consent == consent:
        return
    before = {
        "consentement": customer.marketing_consent,
        "date": json_value(customer.marketing_consent_at),
    }
    customer.marketing_consent = consent
    customer.marketing_consent_at = timezone.now()
    customer.save(update_fields=["marketing_consent", "marketing_consent_at", "updated_at"])
    record(
        actor,
        AuditAction.CUSTOMER_CHANGE,
        customer,
        reason="Consentement",
        before=before,
        after={"consentement": consent, "date": json_value(customer.marketing_consent_at)},
        request=request,
    )


# ------------------------------------------------------- même commande (T-15)
@dataclass
class ReorderLine:
    product_id: int
    product_name: str
    quantity: int
    option_ids: list[int] = field(default_factory=list)
    note: str = ""
    is_available: bool = True
    unavailable_reason: str = ""


def last_order(customer: Customer) -> Any:
    from apps.orders.models import Order, OrderStatus

    return (
        Order.objects.filter(customer=customer)
        .exclude(status__in=[OrderStatus.BROUILLON, OrderStatus.ANNULEE])
        .order_by("-validated_at")
        .prefetch_related("lines__product", "lines__options__option")
        .first()
    )


def reorder_lines(customer: Customer) -> list[ReorderLine]:
    """Articles de la dernière commande, recopiables en 1 clic puis modifiables (EF-04).

    Un produit retiré du catalogue est ignoré ; un produit ou une option épuisé est signalé.
    Les prix ne sont pas recopiés : la nouvelle commande prend les prix actuels du canal.
    """
    order = last_order(customer)
    if order is None:
        return []
    lines = []
    for line in order.lines.all():
        product = line.product
        if not product.is_active:
            continue
        options = [o.option for o in line.options.all()]
        reason = "" if product.is_available else "Produit épuisé"
        if not reason and any(not o.is_available for o in options):
            reason = "Option épuisée : " + ", ".join(o.name for o in options if not o.is_available)
        lines.append(
            ReorderLine(
                product_id=product.pk,
                product_name=product.kitchen_name,
                quantity=line.quantity,
                option_ids=[o.pk for o in options],
                note=line.note,
                is_available=not reason,
                unavailable_reason=reason,
            )
        )
    return lines


def order_summary(order: Any) -> str:
    return (
        " · ".join(f"{line.quantity} {line.product_name}" for line in order.lines.all())
        if order
        else ""
    )


# ------------------------------------------------------ droits des personnes
def export_personal_data(customer: Customer) -> dict[str, Any]:
    """Droit d'accès (loi 2013-450, ENF-12) : tout ce que l'outil sait du client."""
    return {
        "client": {
            "id": customer.pk,
            "nom": customer.name,
            "notes": customer.notes,
            "consentement": customer.marketing_consent,
            "consenti_le": json_value(customer.marketing_consent_at),
            "cree_le": json_value(customer.created_at),
        },
        "telephones": [p.number for p in customer.phones.all()],
        "adresses": [
            {
                "quartier": str(a.neighborhood or a.details),
                "zone": str(a.zone or ""),
                "repere": a.landmark,
            }
            for a in customer.addresses.select_related("neighborhood", "zone")
        ],
        "commandes": [
            {
                "jour": json_value(o.service_date),
                "numero": o.short_number,
                "total": o.total,
                "statut": o.get_status_display(),
            }
            for o in customer.orders.order_by("service_date")
        ],
    }


@transaction.atomic
def anonymize(actor: Any, customer: Customer, *, request: HttpRequest | None = None) -> None:
    """Droit d'effacement / RG-12 : les commandes restent (comptabilité) mais sans données personnelles."""
    if customer.is_anonymized:
        return
    customer.phones.all().delete()
    customer.addresses.all().delete()
    customer.orders.update(
        customer_name=ANONYMIZED_NAME,
        customer_phone="",
        delivery_details="",
        delivery_landmark="",
        note="",
    )
    customer.name = ANONYMIZED_NAME
    customer.notes = ""
    customer.marketing_consent = False
    customer.marketing_consent_at = None
    customer.is_anonymized = True
    customer.save()
    record(
        actor,
        AuditAction.CUSTOMER_CHANGE,
        customer,
        reason="Anonymisation (droit d'effacement)",
        request=request,
    )
