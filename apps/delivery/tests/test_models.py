"""Livraison : livreur obligatoire en interne, motif d'échec, une caisse ouverte par livreur (EF-21, EF-24, EF-25)."""

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.delivery.models import CashSession, Delivery, DeliveryAttempt
from apps.settings_app.models import DeliveryMode, Reason
from tests.factories import OrderFactory, ReasonFactory, UserFactory

pytestmark = pytest.mark.django_db


def test_internal_delivery_requires_a_courier(operator):
    with pytest.raises(IntegrityError), transaction.atomic():
        Delivery.objects.create(
            order=OrderFactory(),
            mode=DeliveryMode.INTERNE,
            assigned_at=timezone.now(),
            assigned_by=operator,
        )
    Delivery.objects.create(
        order=OrderFactory(),
        mode=DeliveryMode.COURSIER_YANGO,
        yango_cost=1500,
        assigned_at=timezone.now(),
        assigned_by=operator,
    )


def test_failed_attempt_requires_a_reason(operator):
    courier = UserFactory(username="yacouba", role="LIVREUR")
    delivery = Delivery.objects.create(
        order=OrderFactory(),
        mode=DeliveryMode.INTERNE,
        courier=courier,
        assigned_at=timezone.now(),
        assigned_by=operator,
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        DeliveryAttempt.objects.create(
            delivery=delivery, departed_at=timezone.now(), outcome="ECHEC"
        )
    reason = ReasonFactory(kind=Reason.Kind.DELIVERY_FAILURE, label="Client injoignable")
    DeliveryAttempt.objects.create(
        delivery=delivery, departed_at=timezone.now(), outcome="ECHEC", failure_reason=reason
    )
    DeliveryAttempt.objects.create(
        delivery=delivery, number=2, departed_at=timezone.now()
    )  # nouvelle tentative


def test_only_one_open_cash_session_per_courier():
    courier = UserFactory(username="yacouba", role="LIVREUR")
    CashSession.objects.create(
        courier=courier, opened_at=timezone.now(), status=CashSession.Status.CLOTUREE
    )
    session = CashSession.objects.create(courier=courier, opened_at=timezone.now())
    with pytest.raises(IntegrityError), transaction.atomic():
        CashSession.objects.create(courier=courier, opened_at=timezone.now())

    session.expected_amount, session.remitted_amount = 21500, 20000
    assert session.difference == -1500
