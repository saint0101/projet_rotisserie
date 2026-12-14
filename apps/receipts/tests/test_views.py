"""Reçus : liste « à émettre », RNE/FNE, WhatsApp, lien public (T-43 à T-45)."""

import datetime as dt

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.payments.models import PaymentMethod
from apps.payments.services import record_payment
from apps.receipts.models import Receipt

pytestmark = pytest.mark.django_db


@pytest.fixture
def receipt(ready_order, operator):
    order = ready_order()
    record_payment(order.pk, operator, method=PaymentMethod.WAVE, reference="W-1")
    return Receipt.objects.get(order=order)


def test_pending_list_shows_paid_orders_without_fiscal_number(login_as, operator, receipt):
    content = login_as(operator).get(reverse("receipts:list")).content.decode()
    assert "À émettre (1)" in content
    assert receipt.display_number in content
    assert "Envoyer par WhatsApp" in content


def test_recording_the_fiscal_number_empties_the_list(login_as, operator, receipt):
    client = login_as(operator)
    client.post(
        reverse("receipts:fiscal", args=[receipt.pk]),
        {"fiscal_type": "FNE", "fiscal_number": "fne-2026-42"},
    )
    content = client.get(reverse("receipts:list")).content.decode()
    assert "À émettre (0)" in content
    assert "Tout est à jour" in content
    assert "FNE-2026-42" in client.get(reverse("receipts:list") + "?onglet=emis").content.decode()


def test_whatsapp_button_records_and_redirects(login_as, operator, receipt):
    response = login_as(operator).get(reverse("receipts:whatsapp", args=[receipt.pk]))
    assert response.status_code == 302
    assert response.url.startswith("https://wa.me/2250707123456?text=")
    assert receipt.token in response.url
    receipt.refresh_from_db()
    assert receipt.whatsapp_sent_at is not None


def test_public_link_works_without_login(client, receipt):
    content = client.get(reverse("receipts_public:show", args=[receipt.token])).content.decode()
    assert receipt.display_number in content
    assert "Poulet entier" in content
    assert "pas un reçu fiscal" in content
    assert "RCCM" not in content  # non renseigné : rien d'affiché
    assert "NCC" not in content


def test_legal_ids_appear_once_filled_in_settings(client, ready_order, operator):
    from apps.settings_app.models import BusinessSettings

    settings = BusinessSettings.load()
    settings.rccm, settings.ncc = "CI-ABJ-2027-B-12345", "1234567 A"
    settings.save()
    order = ready_order()
    record_payment(order.pk, operator, method=PaymentMethod.WAVE, reference="W-2")
    token = Receipt.objects.get(order=order).token
    content = client.get(reverse("receipts_public:show", args=[token])).content.decode()
    assert "RCCM CI-ABJ-2027-B-12345 · NCC 1234567 A" in content


def test_unknown_or_expired_link(client, receipt):
    assert client.get(reverse("receipts_public:show", args=["inconnu"])).status_code == 404
    Receipt.objects.filter(pk=receipt.pk).update(expires_at=timezone.now() - dt.timedelta(days=1))
    response = client.get(reverse("receipts_public:show", args=[receipt.token]))
    assert response.status_code == 410
    assert "Lien expiré" in response.content.decode()


def test_order_detail_shows_receipt_actions(login_as, operator, receipt):
    content = (
        login_as(operator).get(reverse("orders:detail", args=[receipt.order_id])).content.decode()
    )
    assert receipt.display_number in content
    assert "Rattacher" in content


def test_kitchen_cannot_see_receipts(login_as, kitchen_user, receipt):
    assert login_as(kitchen_user).get(reverse("receipts:list")).status_code == 403
