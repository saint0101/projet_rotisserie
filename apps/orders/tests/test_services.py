"""Saisie et validation des commandes (T-16 à T-20, T-22 à T-24)."""

import datetime as dt
import uuid

import pytest
from django.utils import timezone

from apps.audit.models import AuditAction, AuditLog
from apps.orders import services
from apps.orders.models import DailyCounter, Fulfillment, Order, OrderStatus
from apps.payments.models import PaymentMethod, PaymentStatus

pytestmark = pytest.mark.django_db


def phone_order(shop, **extra):
    data = {
        "client_uuid": uuid.uuid4(),
        "channel": "TELEPHONE",
        "fulfillment": Fulfillment.LIVRAISON,
        "customer_id": shop.customer.pk,
        "lines": [
            {
                "product_id": shop.poulet.pk,
                "quantity": 1,
                "option_ids": [shop.attieke.pk],
                "note": "bien grillé",
            },
            {"product_id": shop.bissap.pk, "quantity": 2},
        ],
        "payment_method": PaymentMethod.WAVE,
        "entry_seconds": 28,
    }
    data.update(extra)
    return data


def test_phone_order_is_priced_numbered_timestamped_and_broadcast(
    shop, operator, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks() as callbacks:
        order, created = services.create_order(operator, phone_order(shop))
    assert created
    assert order.status == OrderStatus.VALIDEE
    assert (order.items_total, order.delivery_fee, order.total) == (
        8000,
        1000,
        9000,
    )  # 6 500 + 500 + 2 × 500
    assert order.daily_number == 1
    assert order.delivery_zone == shop.zone
    assert order.delivery_landmark == "Portail vert"
    assert (order.validated_at - order.opened_at).total_seconds() == pytest.approx(
        28, abs=1
    )  # KPI-09
    assert order.estimated_minutes == shop.settings.standard_prep_minutes + 15
    line = order.lines.get(product=shop.poulet)
    assert (line.unit_price, line.options_unit_total, line.note) == (6500, 500, "bien grillé")
    assert [e.to_status for e in order.events.all()] == [OrderStatus.BROUILLON, OrderStatus.VALIDEE]
    assert len(callbacks) == 1  # diffusion en cuisine après le commit


def test_required_option_defaults_when_not_chosen(shop, operator):
    order, _ = services.create_order(
        operator, phone_order(shop, lines=[{"product_id": shop.demi.pk, "quantity": 1}])
    )
    assert [o.option_name for o in order.lines.get().options.all()] == ["Sans"]


def test_same_client_uuid_never_creates_two_orders(shop, operator):
    data = phone_order(shop)
    first, created = services.create_order(operator, data)
    again, created_again = services.create_order(operator, data)  # renvoi après une coupure
    assert created
    assert not created_again
    assert first.pk == again.pk
    assert Order.objects.count() == 1
    assert DailyCounter.objects.get().last_number == 1


def test_daily_numbers_follow_each_other(shop, operator):
    numbers = [services.create_order(operator, phone_order(shop))[0].short_number for _ in range(3)]
    assert numbers == ["001", "002", "003"]


def test_free_delivery_above_threshold(shop, operator):
    order, _ = services.create_order(
        operator, phone_order(shop, lines=[{"product_id": shop.poulet.pk, "quantity": 3}])
    )
    assert order.items_total == 19500
    assert (order.delivery_fee, order.delivery_fee_waived) == (0, True)


def test_glovo_order_uses_glovo_price_reference_and_platform_payment(shop, operator):
    data = {
        "client_uuid": uuid.uuid4(),
        "channel": "GLOVO",
        "platform_reference": "GLV-481022",
        "platform_time": dt.time(12, 0),
        "lines": [{"product_id": shop.poulet.pk, "quantity": 1}],
    }
    order, _ = services.create_order(operator, data)
    assert order.lines.get().unit_price == 7500  # RG-04
    assert (order.delivery_fee, order.total) == (0, 7500)
    assert (order.payment_method, order.payment_status) == (
        PaymentMethod.PLATEFORME,
        PaymentStatus.PAYE,
    )
    assert order.payments.get().method == PaymentMethod.PLATEFORME
    assert order.delivery.mode == "COURSIER_PLATEFORME"

    with pytest.raises(services.OrderInputError, match="déjà été saisie"):
        services.create_order(operator, {**data, "client_uuid": uuid.uuid4()})


def test_platform_reference_and_time_are_required(shop, operator):
    data = {"channel": "GLOVO", "lines": [{"product_id": shop.poulet.pk, "quantity": 1}]}
    with pytest.raises(services.OrderInputError, match="référence et l'heure"):
        services.create_order(operator, data)


def test_counter_order_needs_no_customer_nor_address(shop, operator):
    order, _ = services.create_order(
        operator,
        {
            "channel": "COMPTOIR",
            "customer_name": "Bip 12",
            "lines": [{"product_id": shop.bissap.pk, "quantity": 1}],
        },
    )
    assert (order.fulfillment, order.delivery_fee, order.customer, order.customer_name) == (
        Fulfillment.RETRAIT,
        0,
        None,
        "Bip 12",
    )


def test_phone_pickup_has_no_delivery_fee(shop, operator):
    order, _ = services.create_order(operator, phone_order(shop, fulfillment=Fulfillment.RETRAIT))
    assert (order.delivery_fee, order.delivery_zone) == (0, None)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"channel": ""}, "canal"),
        ({"customer_id": None}, "client"),
        ({"lines": []}, "au moins un article"),
    ],
)
def test_incomplete_entries_are_refused(shop, operator, change, message):
    with pytest.raises(services.OrderInputError, match=message):
        services.create_order(operator, phone_order(shop, **change))


def test_sold_out_product_is_refused(shop, operator):
    shop.poulet.is_available = False
    shop.poulet.save()
    with pytest.raises(services.OrderInputError, match="épuisé"):
        services.create_order(operator, phone_order(shop))


def test_option_of_another_product_is_refused(shop, operator):
    with pytest.raises(services.OrderInputError, match="Option invalide"):
        services.create_order(
            operator,
            phone_order(
                shop,
                lines=[
                    {"product_id": shop.bissap.pk, "quantity": 1, "option_ids": [shop.attieke.pk]}
                ],
            ),
        )


def test_discount_by_operator_needs_manager_pin(shop, operator, manager):
    discount = {"kind": "AMOUNT", "value": 1000, "reason_id": shop.reasons.discount.pk}
    with pytest.raises(services.OrderInputError, match="Code du gérant incorrect"):
        services.create_order(operator, phone_order(shop, discount=discount, manager_pin="0000"))
    order, _ = services.create_order(
        operator, phone_order(shop, discount=discount, manager_pin="7391")
    )
    assert (order.discount_amount, order.total, order.discount_approved_by) == (1000, 8000, manager)
    assert AuditLog.objects.get(action=AuditAction.DISCOUNT).after["remise"] == 1000


def test_wrong_manager_codes_block_discounts_per_person(shop, operator, manager):
    from tests.factories import UserFactory

    discount = {"kind": "AMOUNT", "value": 1000, "reason_id": shop.reasons.discount.pk}
    for _ in range(4):
        with pytest.raises(services.OrderInputError, match="Code du gérant incorrect"):
            services.create_order(
                operator, phone_order(shop, discount=discount, manager_pin="0000")
            )
    with pytest.raises(services.OrderInputError, match="Trop de codes du gérant"):
        services.create_order(operator, phone_order(shop, discount=discount, manager_pin="0000"))
    with pytest.raises(services.OrderInputError, match="Trop de codes du gérant"):
        services.create_order(operator, phone_order(shop, discount=discount, manager_pin="7391"))
    assert AuditLog.objects.filter(action=AuditAction.LOGIN_LOCKOUT).count() == 1

    # Un autre opérateur n'est pas bloqué par les erreurs d'Awa.
    colleague = UserFactory(username="brice", role="OPERATEUR")
    order, _ = services.create_order(
        colleague, phone_order(shop, discount=discount, manager_pin="7391")
    )
    assert order.discount_approved_by == manager


def test_blocked_manager_code_also_blocks_late_updates(shop, operator, manager):
    from apps.accounts import services as account_services
    from apps.orders import transitions

    order, _ = services.create_order(operator, phone_order(shop))
    kitchen = type(operator).objects.create(username="moussa", role="CUISINE")
    transitions.apply(order.pk, OrderStatus.EN_PREPARATION, kitchen)
    for _ in range(5):
        account_services._register_failure("manager_pin", operator)
    with pytest.raises(services.OrderInputError, match="Trop de codes du gérant"):
        services.update_order(
            operator, order.pk, phone_order(shop, manager_pin="7391"), reason="Ajout"
        )


def test_discount_requires_a_reason(shop, operator):
    with pytest.raises(services.OrderInputError, match="motif de la remise"):
        services.create_order(
            operator, phone_order(shop, discount={"kind": "PERCENT", "value": 10})
        )


def test_discount_below_threshold_needs_no_code(shop, operator):
    shop.settings.discount_approval_threshold = 1000
    shop.settings.save()
    order, _ = services.create_order(
        operator,
        phone_order(
            shop, discount={"kind": "AMOUNT", "value": 500, "reason_id": shop.reasons.discount.pk}
        ),
    )
    assert (order.discount_amount, order.discount_approved_by) == (500, None)


def test_cash_above_cap_is_refused(shop, operator):
    shop.settings.cash_cap_per_order = 5000
    shop.settings.save()
    with pytest.raises(services.OrderInputError, match="paiement mobile est exigé"):
        services.create_order(operator, phone_order(shop, payment_method=PaymentMethod.ESPECES))


def test_estimate_counts_the_queue(shop, operator):
    first, _ = services.create_order(operator, phone_order(shop))
    second, _ = services.create_order(operator, phone_order(shop))
    assert (
        second.estimated_minutes == first.estimated_minutes + shop.settings.minutes_per_queued_order
    )


def test_preview_saves_nothing(shop, operator):
    pv = services.preview(operator, phone_order(shop))
    assert pv.totals.total == 9000
    assert not Order.objects.exists()


def test_update_before_preparation_with_reason(shop, operator):
    order, _ = services.create_order(operator, phone_order(shop))
    with pytest.raises(services.OrderInputError, match="motif"):
        services.update_order(operator, order.pk, phone_order(shop), reason="")
    services.update_order(
        operator,
        order.pk,
        phone_order(shop, lines=[{"product_id": shop.demi.pk, "quantity": 2}]),
        reason="Le client change d'avis",
    )
    order.refresh_from_db()
    assert (order.items_total, order.total, order.short_number) == (7000, 8000, "001")
    entry = AuditLog.objects.get(action=AuditAction.ORDER_UPDATE)
    assert entry.before["total"] == 9000
    assert entry.after["total"] == 8000


def test_update_after_preparation_needs_manager_code(shop, operator, manager):
    from apps.orders import transitions

    order, _ = services.create_order(operator, phone_order(shop))
    kitchen = type(operator).objects.create(username="moussa", role="CUISINE")
    transitions.apply(order.pk, OrderStatus.EN_PREPARATION, kitchen)
    with pytest.raises(services.OrderInputError, match="code du gérant"):
        services.update_order(operator, order.pk, phone_order(shop), reason="Ajout")
    services.update_order(operator, order.pk, phone_order(shop, manager_pin="7391"), reason="Ajout")


def test_opening_hours_produce_a_warning_not_a_refusal(shop, operator):
    from apps.settings_app.models import OpeningHours

    OpeningHours.objects.create(weekday=timezone.localdate().weekday(), is_open=False)
    pv = services.preview(operator, phone_order(shop))
    assert "fermé" in pv.warnings[0]
