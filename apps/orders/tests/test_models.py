"""Modèle des commandes : contraintes en base et protections (T-03, EF-06, EF-07, EF-39, RG-15)."""

import datetime as dt

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from apps.orders.models import STATUS_DISPLAY, Order, OrderStatus, OrderStatusEvent
from tests.factories import ChannelFactory, OrderFactory, OrderLineFactory

pytestmark = pytest.mark.django_db


def test_platform_reference_is_unique_per_channel():
    glovo = ChannelFactory(code="GLOVO", label="Glovo", is_platform=True)
    OrderFactory(channel=glovo, platform_reference="GLV-481022")

    with pytest.raises(IntegrityError), transaction.atomic():
        OrderFactory(channel=glovo, platform_reference="GLV-481022")


def test_same_platform_reference_allowed_on_another_channel_and_empty_refs_never_clash():
    glovo = ChannelFactory(code="GLOVO", label="Glovo")
    yango = ChannelFactory(code="YANGO_FOOD", label="Yango Food")
    OrderFactory(channel=glovo, platform_reference="12345")
    OrderFactory(channel=yango, platform_reference="12345")
    OrderFactory(platform_reference="")
    OrderFactory(platform_reference="")


def test_daily_number_is_unique_per_service_day():
    order = OrderFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        OrderFactory(service_date=order.service_date, daily_number=order.daily_number)
    OrderFactory(
        service_date=order.service_date + dt.timedelta(days=1), daily_number=order.daily_number
    )


def test_total_must_equal_items_plus_fee_minus_discount():
    with pytest.raises(IntegrityError), transaction.atomic():
        OrderFactory(items_total=5000, delivery_fee=1000, discount_amount=0, total=5500)


def test_discount_cannot_exceed_order_amount():
    with pytest.raises(IntegrityError), transaction.atomic():
        OrderFactory(items_total=1000, delivery_fee=0, discount_amount=2000, total=0)


def test_reentered_order_requires_declared_time():
    with pytest.raises(IntegrityError), transaction.atomic():
        OrderFactory(is_reentered=True, declared_at=None)
    OrderFactory(is_reentered=True, declared_at=timezone.now())


def test_line_total_must_match_quantity_and_prices():
    OrderLineFactory(quantity=2, unit_price=3500, options_unit_total=500)  # 8 000 cohérent
    with pytest.raises(IntegrityError), transaction.atomic():
        OrderLineFactory(quantity=2, unit_price=3500, options_unit_total=500, line_total=7000)
    with pytest.raises(IntegrityError), transaction.atomic():
        OrderLineFactory(quantity=0)


def test_timestamp_can_be_written_once_but_never_changed():
    order = OrderFactory(prep_started_at=None)
    order.prep_started_at = timezone.now()
    order.status = OrderStatus.EN_PREPARATION
    order.save()  # NULL → valeur : autorisé

    order.prep_started_at += dt.timedelta(minutes=5)
    with pytest.raises(IntegrityError), transaction.atomic():
        order.save()


def test_validated_and_opened_timestamps_are_immutable():
    order = OrderFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        type(order).objects.filter(pk=order.pk).update(
            validated_at=timezone.now() + dt.timedelta(hours=1)
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        type(order).objects.filter(pk=order.pk).update(
            opened_at=timezone.now() - dt.timedelta(hours=1)
        )


def test_other_fields_stay_editable():
    order = OrderFactory()
    order.note = "Sonner deux fois"
    order.status = OrderStatus.EN_PREPARATION
    order.save()
    order.refresh_from_db()
    assert order.note == "Sonner deux fois"


def test_orders_are_never_deleted():
    order = OrderFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        order.delete()


def test_status_history_is_append_only_in_orm_and_in_database():
    order = OrderFactory()
    event = OrderStatusEvent.objects.create(
        order=order, to_status=OrderStatus.VALIDEE, at=timezone.now()
    )

    with pytest.raises(PermissionError):
        event.save()
    with pytest.raises(PermissionError):
        event.delete()
    with pytest.raises(PermissionError):
        OrderStatusEvent.objects.filter(pk=event.pk).update(note="x")
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("UPDATE orders_orderstatusevent SET note = 'x' WHERE id = %s", [event.pk])
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("DELETE FROM orders_orderstatusevent WHERE id = %s", [event.pk])


def test_eight_internal_statuses_and_display_labels():
    assert len(OrderStatus) == 8
    assert set(STATUS_DISPLAY) == set(OrderStatus)
    assert (
        STATUS_DISPLAY[OrderStatus.VALIDEE]
        == STATUS_DISPLAY[OrderStatus.EN_PREPARATION]
        == "En cours"
    )


def test_short_number_and_kpi_time():
    order = OrderFactory(daily_number=7)
    assert order.short_number == "007"
    assert order.kpi_at == order.validated_at

    declared = timezone.now() - dt.timedelta(hours=2)
    reentered = OrderFactory(is_reentered=True, declared_at=declared)
    assert reentered.kpi_at == declared


def test_order_details_load_without_n_plus_one(django_assert_max_num_queries):
    for _ in range(5):
        OrderLineFactory()
    with django_assert_max_num_queries(3):
        orders = list(Order.objects.with_details())
        for order in orders:
            _ = order.channel.label
            for line in order.lines.all():
                list(line.options.all())
