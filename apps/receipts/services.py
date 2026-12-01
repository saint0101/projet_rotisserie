"""Justificatifs électroniques (T-43 à T-45, EF-32 à EF-34, RG-09).

- `ensure_receipt()` émet le justificatif d'une commande payée : numéro annuel continu, sans
  trou, pris sur un compteur verrouillé (`select_for_update`) dans la même transaction ; le
  contenu est figé (le trigger PostgreSQL refuse toute réécriture du numéro et du contenu).
- `record_fiscal()` rattache le numéro RNE/FNE émis hors de l'outil (EF-33, Q-09).
- `whatsapp_url()` prépare le lien wa.me avec le message type « recu » (EF-34).
- `render_pdf()` produit le PDF depuis le contenu figé (WeasyPrint).
"""

import datetime as dt
from typing import Any
from urllib.parse import quote

from django.db import IntegrityError, transaction
from django.template.loader import render_to_string
from django.utils import timezone

from apps.accounts.models import Role
from apps.accounts.permissions import role_allows
from apps.audit.models import AuditAction
from apps.audit.services import record
from apps.core.templatetags.ui import fcfa
from apps.orders.models import Order
from apps.payments.models import PaymentStatus
from apps.settings_app.models import BusinessSettings, MessageTemplate

from .models import Receipt, ReceiptCounter

DEFAULT_MESSAGE = (
    "Bonjour {client}, merci pour votre commande #{numero} chez {enseigne} ({total}). "
    "Votre justificatif : {lien}"
)


class ReceiptError(ValueError):
    """Action refusée ; le message est affichable tel quel."""


# ------------------------------------------------------------------ émission
def build_content(order: Order) -> dict[str, Any]:
    """Tout ce que le justificatif affiche, recopié au moment de l'émission (EF-32)."""
    bs = BusinessSettings.load()
    return {
        "enseigne": bs.company_name,
        "raison_sociale": bs.legal_name,
        "adresse": bs.address,
        "telephone": bs.phone,
        "rccm": bs.rccm,
        "ncc": bs.ncc,
        "mentions": bs.receipt_footer,
        "commande": order.short_number,
        "commande_id": str(order.public_id),
        "jour": order.service_date.isoformat(),
        "canal": order.channel.label,
        "client": order.customer_name,
        "lignes": [
            {
                "quantite": line.quantity,
                "produit": line.product_name,
                "options": [o.option_name for o in line.options.all()],
                "prix_unitaire": line.unit_price + line.options_unit_total,
                "total": line.line_total,
            }
            for line in order.lines.all()
        ],
        "total_articles": order.items_total,
        "frais_livraison": order.delivery_fee,
        "livraison_offerte": order.delivery_fee_waived,
        "a_livrer": order.delivery_zone_id is not None,
        "remise": order.discount_amount,
        "total": order.total,
        "paiements": [
            {
                "moyen": p.get_method_display(),
                "montant": p.amount,
                "reference": p.reference,
                "le": timezone.localtime(p.received_at).isoformat(),
            }
            for p in order.payments.all()
        ],
    }


def _next_number(year: int) -> int:
    """Numéro suivant de l'année, compteur verrouillé jusqu'à la fin de la transaction (RG-09)."""
    try:
        with transaction.atomic():
            ReceiptCounter.objects.get_or_create(year=year)
    except IntegrityError:  # créé au même instant par une autre émission : on le relit verrouillé
        pass
    counter = ReceiptCounter.objects.select_for_update().get(year=year)
    counter.last_number += 1
    counter.save(update_fields=["last_number"])
    return counter.last_number


def ensure_receipt(order_id: int) -> Receipt | None:
    """Émet le justificatif d'une commande payée, une seule fois (idempotent).

    Renvoie None si la commande n'est pas payée : un justificatif atteste un encaissement.
    """
    with transaction.atomic():
        order = (
            Order.objects.select_for_update()
            .select_related("channel")
            .prefetch_related("lines__options", "payments")
            .get(pk=order_id)
        )
        existing = Receipt.objects.filter(order=order).first()
        if existing is not None or order.payment_status != PaymentStatus.PAYE:
            return existing
        now = timezone.now()
        year = timezone.localtime(now).year
        return Receipt.objects.create(
            order=order,
            year=year,
            number=_next_number(year),
            issued_at=now,
            expires_at=now + dt.timedelta(days=BusinessSettings.load().receipt_link_days),
            content=build_content(order),
        )


# ------------------------------------------------------------------ RNE / FNE
def record_fiscal(
    receipt_id: int,
    actor: Any,
    *,
    fiscal_type: str,
    fiscal_number: str,
    request: Any = None,
) -> Receipt:
    """Rattache le numéro RNE/FNE (EF-33). Une correction est réservée au gérant (audit)."""
    if not role_allows(actor, "receipts.send"):
        raise ReceiptError("Votre rôle ne permet pas de rattacher un reçu normalisé.")
    number = fiscal_number.strip().upper()
    if not number:
        raise ReceiptError("Saisissez le numéro attribué par la DGI.")
    if fiscal_type not in Receipt.FiscalType.values:
        raise ReceiptError("Choisissez RNE ou FNE.")
    with transaction.atomic():
        receipt = Receipt.objects.select_for_update().select_related("order").get(pk=receipt_id)
        if receipt.fiscal_number and getattr(actor, "role", "") != Role.GERANT:
            raise ReceiptError("Un numéro est déjà rattaché : seul le gérant peut le corriger.")
        duplicate = Receipt.objects.filter(fiscal_number=number).exclude(pk=receipt.pk).first()
        if duplicate is not None:
            raise ReceiptError(
                f"Ce numéro est déjà rattaché au justificatif {duplicate.display_number}."
            )
        before = {"type": receipt.fiscal_type, "numero": receipt.fiscal_number}
        receipt.fiscal_type = fiscal_type
        receipt.fiscal_number = number
        receipt.fiscal_recorded_at = timezone.now()
        receipt.fiscal_recorded_by = actor
        receipt.save(
            update_fields=[
                "fiscal_type",
                "fiscal_number",
                "fiscal_recorded_at",
                "fiscal_recorded_by",
            ]
        )
        record(
            actor,
            AuditAction.RECEIPT,
            receipt.order,
            request=request,
            before=before if before["numero"] else None,
            after={"justificatif": receipt.display_number, "type": fiscal_type, "numero": number},
            reason="Correction du numéro" if before["numero"] else "",
        )
    return receipt


# ------------------------------------------------------------------ envoi
def public_path(receipt: Receipt) -> str:
    from django.urls import reverse

    return reverse("receipts_public:show", args=[receipt.token])


def whatsapp_url(receipt: Receipt, link: str) -> str | None:
    """Lien wa.me vers le client avec le message type « recu » prérempli (EF-34)."""
    order = receipt.order
    if not order.customer_phone:
        return None
    template = MessageTemplate.objects.filter(code="recu", is_active=True).first()
    body = template.body if template else DEFAULT_MESSAGE
    values = {
        "client": order.customer_name or "",
        "numero": order.short_number,
        "total": fcfa(order.total),
        "lien": link,
        "enseigne": receipt.content.get("enseigne", ""),
        "heure": "",
    }
    try:
        text = body.format(**values)
    except (KeyError, IndexError, ValueError):  # message type mal écrit : on garde le défaut
        text = DEFAULT_MESSAGE.format(**values)
    if link not in text:
        text = f"{text} {link}"
    return f"https://wa.me/225{order.customer_phone}?text={quote(text)}"


def mark_whatsapp_sent(receipt: Receipt) -> None:
    """Date du 1er envoi (le clic ouvre WhatsApp : l'envoi lui-même reste humain)."""
    if receipt.whatsapp_sent_at is None:
        Receipt.objects.filter(pk=receipt.pk, whatsapp_sent_at__isnull=True).update(
            whatsapp_sent_at=timezone.now()
        )


# ------------------------------------------------------------------ PDF
class PdfUnavailable(RuntimeError):
    """WeasyPrint ou ses bibliothèques système (Pango) manquent sur ce poste."""


def render_pdf(receipt: Receipt) -> bytes:
    try:
        from weasyprint import HTML
    except OSError as exc:  # pragma: no cover - dépend du système
        raise PdfUnavailable(str(exc)) from exc
    html = render_to_string("receipts/pdf.html", {"receipt": receipt, "c": receipt.content})
    return HTML(string=html).write_pdf()
