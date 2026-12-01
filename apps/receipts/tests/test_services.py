"""Justificatifs (T-43 à T-45, EF-32 à EF-34, RG-09)."""

from urllib.parse import unquote

import pytest
from django.db import IntegrityError, transaction

from apps.payments.models import PaymentMethod
from apps.payments.services import record_payment
from apps.receipts import services
from apps.receipts.models import Receipt, ReceiptCounter
from apps.settings_app.models import MessageTemplate

pytestmark = pytest.mark.django_db


def _paid(ready_order, operator, ref):
    order = ready_order()
    record_payment(order.pk, operator, method=PaymentMethod.WAVE, reference=ref)
    return Receipt.objects.get(order=order)


def test_numbers_are_continuous_per_year(ready_order, operator):
    receipts = [_paid(ready_order, operator, f"W-{i}") for i in range(3)]
    assert [r.number for r in receipts] == [1, 2, 3]
    assert ReceiptCounter.objects.get(year=receipts[0].year).last_number == 3
    assert receipts[0].display_number.endswith("-000001")


def test_issue_is_idempotent_and_needs_payment(ready_order, operator):
    order = ready_order()
    assert services.ensure_receipt(order.pk) is None  # à payer : pas de justificatif
    record_payment(order.pk, operator, method=PaymentMethod.ESPECES)
    first = Receipt.objects.get(order=order)
    assert services.ensure_receipt(order.pk) == first
    assert ReceiptCounter.objects.get(year=first.year).last_number == 1


def test_content_is_frozen_with_lines_totals_payment_and_mentions(ready_order, operator, shop):
    receipt = _paid(ready_order, operator, "W-1")
    c = receipt.content
    assert c["lignes"][0]["produit"] == "Poulet entier"
    assert c["total"] == 7500
    assert c["paiements"][0]["reference"] == "W-1"
    assert "pas un reçu fiscal" in c["mentions"]
    receipt.content = {"total": 1}
    with pytest.raises(IntegrityError), transaction.atomic():
        receipt.save()


def test_link_token_is_long_and_unique(ready_order, operator):
    a, b = _paid(ready_order, operator, "W-1"), _paid(ready_order, operator, "W-2")
    assert len(a.token) >= 40
    assert a.token != b.token


def test_fiscal_number_is_unique_and_correction_is_for_the_manager(ready_order, operator, manager):
    a, b = _paid(ready_order, operator, "W-1"), _paid(ready_order, operator, "W-2")
    services.record_fiscal(a.pk, operator, fiscal_type="FNE", fiscal_number=" fne-2026-1 ")
    a.refresh_from_db()
    assert a.fiscal_number == "FNE-2026-1"
    assert a.fiscal_recorded_by == operator
    with pytest.raises(services.ReceiptError, match="déjà rattaché au justificatif"):
        services.record_fiscal(b.pk, operator, fiscal_type="FNE", fiscal_number="FNE-2026-1")
    with pytest.raises(services.ReceiptError, match="seul le gérant"):
        services.record_fiscal(a.pk, operator, fiscal_type="FNE", fiscal_number="FNE-2026-9")
    services.record_fiscal(a.pk, manager, fiscal_type="RNE", fiscal_number="RNE-1")
    assert list(Receipt.objects.pending_fiscal()) == [b]


def test_whatsapp_link_uses_the_message_template(ready_order, operator):
    MessageTemplate.objects.create(
        code="recu", title="Reçu", body="Bonjour {client}, commande #{numero} : {lien}"
    )
    receipt = _paid(ready_order, operator, "W-1")
    url = services.whatsapp_url(receipt, "https://ex.ci/r/abc/")
    assert url.startswith("https://wa.me/2250707123456?text=")
    assert unquote(url.split("text=")[1]) == (
        f"Bonjour Aya Kouassi, commande #{receipt.order.short_number} : https://ex.ci/r/abc/"
    )
    services.mark_whatsapp_sent(receipt)
    receipt.refresh_from_db()
    assert receipt.whatsapp_sent_at is not None


def test_pdf_is_rendered_from_frozen_content(ready_order, operator):
    receipt = _paid(ready_order, operator, "W-1")
    try:
        pdf = services.render_pdf(receipt)
    except services.PdfUnavailable:
        pytest.skip(
            "WeasyPrint : bibliothèques système absentes sur ce poste (présentes en Docker)"
        )
    assert pdf.startswith(b"%PDF")
