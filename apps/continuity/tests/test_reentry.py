"""Mode dégradé papier (T-60, EF-57) : panne, ressaisie avec l'heure réelle."""

import datetime as dt
import json
import uuid

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.continuity import services
from apps.continuity.models import Outage
from apps.dashboard import services as kpis
from apps.orders.models import Order, OrderStatus
from apps.payments.models import PaymentStatus

pytestmark = pytest.mark.django_db
S = OrderStatus


def slip(shop, **extra):
    data = {
        "client_uuid": uuid.uuid4(),
        "channel": "TELEPHONE",
        "customer_id": shop.customer.pk,
        "lines": [{"product_id": shop.poulet.pk, "quantity": 5}],  # 32 500 F > plafond espèces
        "payment_method": "ESPECES",
    }
    data.update(extra)
    return data


def an_hour_ago() -> dt.time:
    return (timezone.localtime() - dt.timedelta(hours=1)).time().replace(second=0, microsecond=0)


def test_outage_lifecycle(operator, kitchen_user):
    outage = services.start_outage(operator, cause="Internet")
    with pytest.raises(services.ContinuityError, match="déjà"):
        services.start_outage(operator)
    assert services.current_outage() == outage
    services.end_outage(operator)
    assert services.current_outage() is None
    with pytest.raises(services.ContinuityError, match="rôle"):
        services.start_outage(kitchen_user)


def test_served_slip_is_paid_closed_and_counted_at_its_time(shop, operator):
    outage = services.start_outage(operator)
    Outage.objects.filter(pk=outage.pk).update(started_at=timezone.now() - dt.timedelta(hours=2))
    order = services.reenter_order(operator, slip(shop), declared_time=an_hour_ago(), served=True)
    assert (order.status, order.payment_status) == (S.LIVREE, PaymentStatus.PAYE)
    assert order.is_reentered
    assert order.outage_id == outage.pk
    assert order.declared_at < order.validated_at
    assert order.prep_started_at is None  # heures d'étape inconnues
    start, end = kpis.day_bounds(timezone.localdate())
    k = kpis.compute(start, end)
    assert (k.delivered, k.revenue) == (1, order.total)
    assert k.kitchen_wait_median is None
    assert k.entry_median is None


def test_unserved_slip_goes_to_the_kitchen(shop, operator):
    order = services.reenter_order(
        operator, slip(shop, payment_method=""), declared_time=an_hour_ago(), served=False
    )
    assert order.status == S.VALIDEE
    assert order in Order.objects.in_kitchen_queue()


def test_served_slip_needs_a_payment(shop, operator):
    with pytest.raises(services.ContinuityError, match="payé"):
        services.reenter_order(
            operator, slip(shop, payment_method=""), declared_time=an_hour_ago(), served=True
        )
    assert not Order.objects.exists()  # tout ou rien


def test_slip_written_late_yesterday_is_dated_yesterday():
    now = timezone.make_aware(dt.datetime(2026, 12, 2, 0, 30))
    moment = services.declared_moment(dt.time(23, 40), now=now)
    assert moment.date() == dt.date(2026, 12, 1)


def test_ordinary_validated_order_cannot_jump_to_delivered(shop, operator, ready_order):
    from apps.orders import services as order_services
    from apps.orders import transitions

    order = order_services.create_order(operator, slip(shop, payment_method=""))[0]
    with pytest.raises(transitions.TransitionError, match="Impossible"):
        transitions.apply(order.pk, S.LIVREE, operator)


def test_reentry_screens(login_as, operator, shop):
    client = login_as(operator)
    content = client.get(reverse("continuity:index")).content.decode()
    assert "Ressaisir un bon" in content
    assert "Déclarer une panne" in content
    entry = client.get(reverse("continuity:entry")).content.decode()
    assert "Heure écrite sur le bon" in entry
    assert reverse("continuity:submit") in entry
    body = {**slip(shop), "client_uuid": str(uuid.uuid4()), "declared_time": "", "served": "1"}
    bad = client.post(
        reverse("continuity:submit"), json.dumps(body), content_type="application/json"
    )
    assert bad.status_code == 400
    body["declared_time"] = an_hour_ago().strftime("%H:%M")
    ok = client.post(
        reverse("continuity:submit"), json.dumps(body), content_type="application/json"
    )
    assert ok.json()["ok"]
    assert ok.json()["redirect"] == reverse("continuity:index")
    listing = client.get(reverse("continuity:index")).content.decode()
    assert body["declared_time"] in listing
    assert "Livrée" in listing


def test_kitchen_cannot_reenter(login_as, kitchen_user):
    assert login_as(kitchen_user).get(reverse("continuity:index")).status_code == 403
