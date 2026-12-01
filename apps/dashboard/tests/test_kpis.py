"""KPI-01 à KPI-15 (T-48, EF-38) : les chiffres sont identiques à un recalcul manuel sur 50 commandes.

Le jeu de 50 commandes est décrit ligne par ligne (`SPEC`) ; les valeurs attendues sont
recalculées ici « à la main », sans le code du service, à partir de cette description.
"""

import datetime as dt
import math
import statistics

import pytest
from django.utils import timezone

from apps.dashboard import services
from apps.delivery.models import Delivery, DeliveryAttempt
from apps.orders.models import OrderStatus
from apps.payments.models import Payment
from tests.factories import OrderFactory, OrderLineFactory, UserFactory

pytestmark = pytest.mark.django_db
S = OrderStatus
DAY = dt.date(2026, 11, 20)


def at(hour: int, minute: int, second: int = 0, day: dt.date = DAY) -> dt.datetime:
    return timezone.make_aware(dt.datetime.combine(day, dt.time(hour, minute, second)))


def spec(i: int) -> dict:
    """Description d'une commande du jeu (déterministe)."""
    channel = ("phone", "glovo", "counter")[i % 3]
    validated = at(11, 0) + dt.timedelta(minutes=7 * i)
    kind = "cancelled" if i % 10 == 9 else "open" if i % 10 == 8 else "delivered"
    row = {
        "i": i,
        "channel": channel,
        "validated": validated,
        "entry_s": 20 + i % 30,
        "kind": kind,
        "total": 3000 + 500 * (i % 7),
        "qty": 1 + i % 3,
        "product": ("poulet", "demi", "bissap")[i % 3 if i % 4 else 0],
        "reentered": i in (4, 14),
        "platform_lag": (i % 6 + 2) if channel == "glovo" else None,
        "estimated": 40,
    }
    if kind != "cancelled":
        row["wait"] = i % 5 + 1
        row["prep"] = 8 + i % 4
    if kind == "delivered":
        row["trip"] = 10 + i % 7
        row["cash"] = i % 3 == 0 and channel != "glovo"
        row["failed_first"] = i % 10 == 7 and channel == "phone"
    return row


SPEC = [spec(i) for i in range(50)]


@pytest.fixture
def dataset(shop):
    courier = UserFactory(
        username="yacouba", first_name="Yacouba", last_name="Sylla", role="LIVREUR"
    )
    channels = {"phone": shop.phone, "glovo": shop.glovo, "counter": shop.counter}
    products = {"poulet": shop.poulet, "demi": shop.demi, "bissap": shop.bissap}
    for r in SPEC:
        validated = r["validated"]
        kpi_time = validated
        if r["reentered"]:  # ressaisi 3 h plus tard, compté à l'heure déclarée
            validated = validated + dt.timedelta(hours=3)
        fields = {
            "channel": channels[r["channel"]],
            "opened_at": validated - dt.timedelta(seconds=r["entry_s"]),
            "validated_at": validated,
            "items_total": r["total"],
            "delivery_fee": 0,
            "estimated_minutes": r["estimated"],
            "is_reentered": r["reentered"],
            "declared_at": kpi_time if r["reentered"] else None,
            "fulfillment": "RETRAIT" if r["channel"] == "counter" else "LIVRAISON",
        }
        if r["platform_lag"]:
            fields["platform_time"] = validated - dt.timedelta(minutes=r["platform_lag"])
            fields["platform_reference"] = f"GL-{r['i']}"
        if r["kind"] == "cancelled":
            fields.update(
                status=S.ANNULEE,
                cancelled_at=validated + dt.timedelta(minutes=2),
                cancellation_reason=shop.reasons.cancel,
            )
        else:
            start = validated + dt.timedelta(minutes=r["wait"])
            ready = start + dt.timedelta(minutes=r["prep"])
            fields.update(
                prep_started_at=start,
                ready_at=ready,
                status=S.LIVREE if r["kind"] == "delivered" else S.PRETE,
            )
            if r["kind"] == "delivered":
                fields["delivered_at"] = ready + dt.timedelta(minutes=r["trip"])
                fields["payment_status"] = "PAYE"
        order = OrderFactory(**fields)
        line_qty = r["qty"] if r["total"] % r["qty"] == 0 else 1
        OrderLineFactory(
            order=order,
            product=products[r["product"]],
            product_name=products[r["product"]].name,
            quantity=line_qty,
            unit_price=r["total"] // line_qty,
        )
        r["line_qty"] = line_qty
        if r["kind"] != "delivered":
            continue
        method = "PLATEFORME" if r["channel"] == "glovo" else "ESPECES" if r["cash"] else "WAVE"
        Payment.objects.create(
            order=order,
            method=method,
            amount=order.total,
            received_at=order.delivered_at,
            received_by=order.created_by,
            reference="" if method in ("ESPECES", "PLATEFORME") else f"W{r['i']}",
            collected_by_courier=courier
            if method == "ESPECES" and r["channel"] == "phone"
            else None,
        )
        if r["channel"] == "phone":
            delivery = Delivery.objects.create(
                order=order,
                mode="INTERNE",
                courier=courier,
                assigned_at=order.ready_at,
                assigned_by=order.created_by,
            )
            number = 1
            if r["failed_first"]:
                DeliveryAttempt.objects.create(
                    delivery=delivery,
                    number=1,
                    courier=courier,
                    departed_at=order.ready_at,
                    ended_at=order.ready_at + dt.timedelta(minutes=5),
                    outcome="ECHEC",
                    failure_reason=shop.reasons.failure,
                )
                number = 2
            DeliveryAttempt.objects.create(
                delivery=delivery,
                number=number,
                courier=courier,
                departed_at=order.ready_at,
                ended_at=order.delivered_at,
                outcome="LIVREE",
            )
    return courier


def manual_p90(values):
    ordered = sorted(values)
    return ordered[math.ceil(0.9 * len(ordered)) - 1]


def test_fifty_orders_match_a_manual_recalculation(dataset, shop):
    k = services.compute(*services.day_bounds(DAY))
    delivered = [r for r in SPEC if r["kind"] == "delivered"]
    timed = [r for r in SPEC if not r["reentered"]]
    timed_delivered = [r for r in delivered if not r["reentered"]]

    assert k.validated == 50
    # KPI-01 à KPI-03
    revenue = sum(r["total"] for r in delivered)
    assert (k.delivered, k.revenue) == (len(delivered), revenue)
    assert k.basket == revenue / len(delivered)
    assert k.by_channel["Glovo"] == (
        sum(1 for r in delivered if r["channel"] == "glovo"),
        sum(r["total"] for r in delivered if r["channel"] == "glovo"),
    )
    # KPI-04
    names = {"poulet": "Poulet entier", "demi": "Demi-poulet", "bissap": "Bissap"}
    sold: dict[str, int] = {}
    for r in delivered:
        sold[names[r["product"]]] = sold.get(names[r["product"]], 0) + r["line_qty"]
    assert dict(k.top) == sold
    # KPI-05 : 50 commandes, une toutes les 7 min dès 11 h (les ressaisies à leur heure déclarée)
    assert sum(n for _, n in k.slots) == 50
    assert dict(k.slots)[dt.time(11, 0)] == 3  # 11:00, 11:07, 11:14
    # KPI-06, KPI-07
    waits = [r["wait"] for r in timed if r["kind"] != "cancelled"]
    assert k.kitchen_wait_median == statistics.median(waits)
    assert k.kitchen_wait_p90 == manual_p90(waits)
    assert k.prep_median == statistics.median(
        [r["prep"] for r in timed if r["kind"] != "cancelled"]
    )
    # KPI-08 : t_plateforme s'il est connu
    leads = [r["wait"] + r["prep"] + r["trip"] + (r["platform_lag"] or 0) for r in timed_delivered]
    assert k.delivery_median == statistics.median(leads)
    assert k.delivery_p90 == manual_p90(leads)
    # KPI-09
    entries = [r["entry_s"] for r in timed]
    assert k.entry_median == statistics.median(entries)
    assert k.entry_fast_share == sum(1 for s in entries if s <= 35) / len(entries)
    # KPI-10
    # KPI-10 : t_saisie − t_plateforme (t_saisie = validation − durée de saisie)
    assert k.platform_lag_median == pytest.approx(
        statistics.median(
            [(r["platform_lag"] * 60 - r["entry_s"]) / 60 for r in timed if r["platform_lag"]]
        )
    )
    # KPI-11 : délai annoncé de 40 min (depuis la validation)
    on_time = sum(1 for r in timed_delivered if r["wait"] + r["prep"] + r["trip"] <= 40)
    assert k.on_time_count == (on_time, len(timed_delivered))
    # KPI-12
    cash = sum(r["total"] for r in delivered if r["cash"])
    assert k.cash_share == cash / revenue
    # KPI-13
    cancelled = [r for r in SPEC if r["kind"] == "cancelled"]
    assert (k.cancelled, k.cancel_rate) == (len(cancelled), len(cancelled) / 50)
    assert k.cancel_reasons == [("Client a annulé", len(cancelled))]
    # KPI-14
    phone = [r for r in delivered if r["channel"] == "phone"]
    failures = sum(1 for r in phone if r["failed_first"])
    assert (k.departures, k.failures) == (len(phone) + failures, failures)
    assert k.failure_rate == failures / (len(phone) + failures)
    # KPI-15
    (row,) = k.couriers
    assert (row.name, row.runs, row.failures) == ("Yacouba Sylla", len(phone), failures)
    assert row.trip_median == statistics.median([r["trip"] for r in phone])
    assert row.cash == sum(r["total"] for r in phone if r["cash"])


def test_reentered_orders_count_at_their_declared_time(dataset):
    # La commande 4 est déclarée à 11:28, ressaisie à 14:28 : elle compte dans la tranche 11:15.
    slots = dict(services.compute(*services.day_bounds(DAY)).slots)
    morning = services.compute(at(11, 0), at(11, 30))
    assert morning.validated == 5  # 11:00, 11:07, 11:14, 11:21, 11:28 (ressaisie)
    assert slots[dt.time(11, 15)] == 2


def test_journee_compares_with_the_same_time_yesterday(dataset):
    now = at(12, 0, day=DAY + dt.timedelta(days=1))
    day = services.journee(DAY + dt.timedelta(days=1), now=now)
    assert day.today.validated == 0
    assert day.yesterday.end == at(12, 0)  # hier jusqu'à 12:00 seulement
    assert day.yesterday.validated == 9  # 11:00 → 11:56
    revenue = next(c for c in day.groups[0][1] if c.code == "KPI-01")
    assert revenue.yesterday.startswith("hier")
    full = services.journee(DAY, now=now)  # jour passé : journée entière
    assert full.today.validated == 50


def test_kpi_card_delta_and_tone():
    better = services.card("KPI-01", "CA", 120, 100, "fcfa", 1)
    assert (better.delta, better.tone, better.arrow) == ("+20 %", "good", "arrow-up")
    slower = services.card("KPI-06", "Attente", 7.0, 5.0, "min", -1)
    assert (slower.delta, slower.tone) == ("+2 min", "bad")
    assert services.card("KPI-12", "Espèces", 0.4, 0.5, "pct", -1).delta == "−10 pts"
    assert services.card("KPI-01", "CA", 100, 0, "fcfa", 1).delta == ""
    assert services.card("KPI-03", "Panier", None, 10, "fcfa", 1).value == "—"


def test_percentiles_use_the_nearest_rank():
    assert services.p90(list(range(1, 11))) == 9
    assert services.p90([5]) == 5
    assert services.median([]) is None
    assert services.p90([]) is None
