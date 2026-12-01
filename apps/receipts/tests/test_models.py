"""Justificatifs : numérotation sans doublon, jamais supprimés, contenu figé (RG-09, EF-32)."""

import datetime as dt

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.receipts.models import Receipt
from tests.factories import OrderFactory

pytestmark = pytest.mark.django_db


def make_receipt(number=1, **kwargs):
    now = timezone.now()
    return Receipt.objects.create(
        order=kwargs.pop("order", None) or OrderFactory(),
        year=now.year,
        number=number,
        issued_at=now,
        expires_at=now + dt.timedelta(days=90),
        content={"total": 4500},
        **kwargs,
    )


def test_number_is_unique_per_year_and_formatted():
    receipt = make_receipt(number=12)
    assert receipt.display_number == f"{receipt.year}-000012"
    with pytest.raises(IntegrityError), transaction.atomic():
        make_receipt(number=12)


def test_token_is_long_random_and_unique():
    a, b = make_receipt(1), make_receipt(2)
    assert a.token != b.token
    assert len(a.token) >= 43  # 256 bits en base64 url


def test_receipt_cannot_be_deleted():
    receipt = make_receipt()
    with pytest.raises(IntegrityError), transaction.atomic():
        receipt.delete()


def test_number_and_content_are_frozen_but_fiscal_link_can_be_added(operator):
    receipt = make_receipt()
    receipt.fiscal_type = Receipt.FiscalType.FNE
    receipt.fiscal_number = "FNE-2026-118934"
    receipt.fiscal_recorded_at = timezone.now()
    receipt.fiscal_recorded_by = operator
    receipt.save()

    receipt.number = 99
    with pytest.raises(IntegrityError), transaction.atomic():
        receipt.save()
    with pytest.raises(IntegrityError), transaction.atomic():
        Receipt.objects.filter(pk=receipt.pk).update(content={"total": 1})


def test_fiscal_number_is_unique():
    make_receipt(1, fiscal_number="FNE-1")
    make_receipt(2)
    make_receipt(3)  # plusieurs justificatifs sans RNE/FNE : autorisé
    with pytest.raises(IntegrityError), transaction.atomic():
        make_receipt(4, fiscal_number="FNE-1")
