"""Écran de production (T-26 à T-30)."""

import datetime as dt
import uuid
from unittest import mock

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.orders import services
from apps.orders.models import OrderStatus
from tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def cook(login_as):
    return login_as(UserFactory(username="moussa", role="CUISINE"))


def make_order(shop, operator, product=None, quantity=1):
    product = product or shop.poulet
    return services.create_order(
        operator,
        {
            "client_uuid": uuid.uuid4(),
            "channel": "TELEPHONE",
            "customer_id": shop.customer.pk,
            "lines": [{"product_id": product.pk, "quantity": quantity}],
        },
    )[0]


def test_queue_in_arrival_order_with_totals_to_produce(cook, operator, shop):
    first = make_order(shop, operator, quantity=2)
    make_order(shop, operator, product=shop.demi, quantity=3)
    content = cook.get(reverse("kitchen:home")).content.decode()
    assert content.index("#001") < content.index("#002")
    assert "2 × Poulet entier" in content  # T-29
    assert "3 × Demi-poulet" in content
    assert 'data-bs-theme="dark"' in content
    assert first.short_number in content


def test_start_then_finish_in_one_touch_each(cook, operator, shop):
    order = make_order(shop, operator)
    response = cook.post(
        reverse("kitchen:advance", args=[order.pk]),
        {"to": "EN_PREPARATION"},
        HTTP_HX_REQUEST="true",
    )
    assert "Terminer" in response.content.decode()
    cook.post(reverse("kitchen:advance", args=[order.pk]), {"to": "PRETE"}, HTTP_HX_REQUEST="true")
    order.refresh_from_db()
    assert order.status == OrderStatus.PRETE
    assert order.prep_started_at <= order.ready_at
    assert "#001" not in cook.get(reverse("kitchen:queue")).content.decode()  # sort de la file


def test_late_order_is_highlighted(cook, operator, shop):
    make_order(shop, operator)
    assert "En retard" not in cook.get(reverse("kitchen:queue")).content.decode()
    later = timezone.now() + dt.timedelta(minutes=shop.settings.kitchen_alert_minutes + 1)
    with mock.patch(
        "apps.kitchen.views.timezone.now", return_value=later
    ):  # le temps passe (EF-19)
        content = cook.get(reverse("kitchen:queue")).content.decode()
    assert "En retard" in content
    assert "is-late" in content


def test_operator_cannot_drive_the_kitchen(login_as, operator, shop):
    order = make_order(shop, operator)
    assert (
        login_as(operator)
        .post(reverse("kitchen:advance", args=[order.pk]), {"to": "EN_PREPARATION"})
        .status_code
        == 403
    )


def test_ticket_only_when_enabled(cook, operator, shop):
    order = make_order(shop, operator)
    assert cook.get(reverse("kitchen:ticket", args=[order.pk])).status_code == 404
    shop.settings.kitchen_ticket_enabled = True
    shop.settings.save()
    assert "window.print()" in cook.get(reverse("kitchen:ticket", args=[order.pk])).content.decode()
