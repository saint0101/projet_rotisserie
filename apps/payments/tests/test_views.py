"""Encaissement au poste (T-38, T-39)."""

import pytest
from django.urls import reverse

from apps.orders.models import Order
from apps.payments.models import PaymentStatus

pytestmark = pytest.mark.django_db


def test_collect_page_offers_mobile_money_first(login_as, operator, ready_order):
    order = ready_order()
    content = login_as(operator).get(reverse("payments:collect", args=[order.pk])).content.decode()
    assert content.index("Wave") < content.index("Espèces")
    assert "Référence de la transaction" in content
    assert "Confirmer · payé" in content
    assert "Plateforme" not in content


def test_collect_with_reference_marks_paid(login_as, operator, ready_order):
    order = ready_order()
    response = login_as(operator).post(
        reverse("payments:collect", args=[order.pk]),
        {"method": "ORANGE_MONEY", "reference": "om123"},
    )
    assert response.url == reverse("orders:detail", args=[order.pk])
    assert Order.objects.get(pk=order.pk).payment_status == PaymentStatus.PAYE


def test_collect_error_is_shown_on_the_page(login_as, operator, ready_order):
    order = ready_order()
    response = login_as(operator).post(
        reverse("payments:collect", args=[order.pk]), {"method": "WAVE"}, follow=True
    )
    assert "référence de la transaction est obligatoire" in response.content.decode()


def test_cash_is_disabled_above_the_cap(login_as, operator, ready_order):
    order = ready_order(quantity=5)
    content = login_as(operator).get(reverse("payments:collect", args=[order.pk])).content.decode()
    assert "Espèces refusées" in content


def test_waiver_from_the_detail(login_as, operator, ready_order, shop):
    order = ready_order()
    client = login_as(operator)
    assert (
        "Livrer sans encaisser"
        in client.get(reverse("orders:detail", args=[order.pk])).content.decode()
    )
    client.post(reverse("payments:waive", args=[order.pk]), {"reason": shop.reasons.waiver.pk})
    assert Order.objects.get(pk=order.pk).payment_waiver_reason == shop.reasons.waiver


def test_courier_and_kitchen_cannot_use_the_collect_page(
    login_as, courier, kitchen_user, ready_order
):
    order = ready_order()
    url = reverse("payments:collect", args=[order.pk])
    assert login_as(courier).get(url).status_code == 403
    assert login_as(kitchen_user).get(url).status_code == 403
