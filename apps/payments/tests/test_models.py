"""Encaissements : référence obligatoire et unique (EF-28, RG-15)."""

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.payments.models import Payment, PaymentMethod
from tests.factories import OrderFactory

pytestmark = pytest.mark.django_db


def make_payment(order, operator, **kwargs):
    data = {
        "method": PaymentMethod.WAVE,
        "amount": order.total,
        "reference": "WV-123",
        "received_at": timezone.now(),
    }
    data.update(kwargs)
    return Payment.objects.create(order=order, received_by=operator, **data)


def test_mobile_money_reference_cannot_be_reused(operator):
    make_payment(OrderFactory(), operator, reference="WV-7F3K2M9Q")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_payment(
            OrderFactory(), operator, method=PaymentMethod.ORANGE_MONEY, reference="WV-7F3K2M9Q"
        )


@pytest.mark.parametrize(
    "method",
    [
        PaymentMethod.WAVE,
        PaymentMethod.ORANGE_MONEY,
        PaymentMethod.MTN_MOMO,
        PaymentMethod.MOOV,
        PaymentMethod.CARTE,
    ],
)
def test_reference_required_for_mobile_money_and_card(operator, method):
    with pytest.raises(IntegrityError), transaction.atomic():
        make_payment(OrderFactory(), operator, method=method, reference="")


@pytest.mark.parametrize("method", [PaymentMethod.ESPECES, PaymentMethod.PLATEFORME])
def test_cash_and_platform_need_no_reference(operator, method):
    make_payment(OrderFactory(), operator, method=method, reference="")
    make_payment(OrderFactory(), operator, method=method, reference="")


def test_amount_must_be_positive(operator):
    with pytest.raises(IntegrityError), transaction.atomic():
        make_payment(OrderFactory(), operator, amount=0)
