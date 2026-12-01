"""Livraison et caisse livreur (T-32 à T-36, EF-21 à EF-25, RG-06, RG-07, Q-23)."""

import datetime as dt
import uuid

import pytest

from apps.audit.models import AuditAction, AuditLog
from apps.delivery import services
from apps.delivery.models import CashSession, Delivery, DeliveryAttempt
from apps.orders import services as order_services
from apps.orders import transitions
from apps.orders.models import Fulfillment, Order, OrderStatus
from apps.payments.models import PaymentMethod, PaymentStatus
from apps.receipts.models import Receipt
from tests.factories import UserFactory

pytestmark = pytest.mark.django_db
S = OrderStatus


# ------------------------------------------------------------------ affectation
def test_internal_mode_requires_a_courier(ready_order, operator):
    order = ready_order(assign=False)
    with pytest.raises(services.DeliveryError, match="livreur interne"):
        services.assign(order.pk, operator, mode="INTERNE")


def test_yango_courier_records_the_cost(ready_order, operator):
    order = ready_order(assign=False)
    delivery = services.assign(order.pk, operator, mode="COURSIER_YANGO", yango_cost=1500)
    assert (delivery.mode, delivery.courier, delivery.yango_cost) == ("COURSIER_YANGO", None, 1500)


def test_platform_courier_is_only_for_platforms(ready_order, operator):
    order = ready_order(assign=False)
    with pytest.raises(services.DeliveryError, match="plateforme"):
        services.assign(order.pk, operator, mode="COURSIER_PLATEFORME")


def test_courier_cannot_change_after_departure(ready_order, operator, courier):
    order = ready_order()
    transitions.apply(order.pk, S.EN_LIVRAISON, courier)
    with pytest.raises(services.DeliveryError, match="déjà partie"):
        services.assign(order.pk, operator, mode="COURSIER_YANGO")


def test_pickup_orders_have_no_delivery(shop, operator):
    order = order_services.create_order(
        operator,
        {
            "client_uuid": uuid.uuid4(),
            "channel": "TELEPHONE",
            "customer_id": shop.customer.pk,
            "fulfillment": Fulfillment.RETRAIT,
            "lines": [{"product_id": shop.poulet.pk, "quantity": 1}],
        },
    )[0]
    with pytest.raises(services.DeliveryError, match="emporter"):
        services.assign(order.pk, operator, mode="COURSIER_YANGO")


def test_suggestion_is_the_least_busy_available_courier(ready_order, operator, courier):
    other = UserFactory(username="didier", first_name="Didier", role="LIVREUR")
    ready_order()  # une course pour Yacouba
    choices = {c.user.username: c for c in services.courier_choices()}
    assert choices["yacouba"].active_runs == 1
    assert choices["didier"].suggested
    assert not choices["yacouba"].suggested
    assert other.pk in {c.user.pk for c in services.courier_choices()}


def test_kitchen_cannot_assign(ready_order, kitchen_user):
    order = ready_order(assign=False)
    with pytest.raises(services.DeliveryError, match="rôle"):
        services.assign(order.pk, kitchen_user, mode="COURSIER_YANGO")


# ------------------------------------------------------------------ départ et tentatives
def test_departure_payment_and_failure_create_attempts(ready_order, courier, operator, shop):
    order = ready_order()
    transitions.apply(order.pk, S.EN_LIVRAISON, courier)
    transitions.apply(order.pk, S.ECHEC, courier, reason=shop.reasons.failure, note="3 appels")
    transitions.apply(order.pk, S.EN_LIVRAISON, operator)  # nouvelle tentative
    services.complete_delivery(order.pk, courier, method=PaymentMethod.ESPECES)
    attempts = list(DeliveryAttempt.objects.filter(delivery__order=order))
    assert [(a.number, a.outcome) for a in attempts] == [(1, "ECHEC"), (2, "LIVREE")]
    assert attempts[0].failure_reason == shop.reasons.failure
    assert attempts[0].note == "3 appels"
    assert all(a.courier == courier and a.ended_at for a in attempts)
    order.refresh_from_db()
    assert (order.status, order.payment_status) == (S.LIVREE, PaymentStatus.PAYE)
    assert Receipt.objects.filter(order=order).exists()


def test_order_above_cash_cap_cannot_leave_unpaid(ready_order, courier, operator):
    order = ready_order(quantity=5)  # 32 500 F CFA
    with pytest.raises(transitions.TransitionError, match="paiement mobile"):
        transitions.apply(order.pk, S.EN_LIVRAISON, courier)
    from apps.payments.services import record_payment

    record_payment(order.pk, operator, method=PaymentMethod.WAVE, reference="W-9")
    assert transitions.apply(order.pk, S.EN_LIVRAISON, courier).status == S.EN_LIVRAISON


def test_courier_over_pocket_cap_must_deposit_before_leaving(ready_order, courier, operator, shop):
    shop.settings.courier_cash_cap = 10000
    shop.settings.save()
    first = ready_order(quantity=2)  # 13 000 F CFA en espèces
    transitions.apply(first.pk, S.EN_LIVRAISON, courier)
    services.complete_delivery(first.pk, courier, method=PaymentMethod.ESPECES)
    second = ready_order()
    with pytest.raises(transitions.TransitionError, match="dépôt"):
        transitions.apply(second.pk, S.EN_LIVRAISON, courier)
    services.record_deposit(courier.pk, 5000, operator)
    assert transitions.apply(second.pk, S.EN_LIVRAISON, courier).status == S.EN_LIVRAISON


def test_courier_acts_only_on_his_runs(ready_order):
    stranger = UserFactory(username="didier", role="LIVREUR")
    order = ready_order()
    with pytest.raises(transitions.TransitionError, match="pas confiée"):
        transitions.apply(order.pk, S.EN_LIVRAISON, stranger)
    with pytest.raises(services.DeliveryError, match="pas confiée"):
        services.complete_delivery(order.pk, stranger)


def test_platform_order_is_handed_over_and_gets_a_receipt(shop, operator, kitchen_user):
    order = order_services.create_order(
        operator,
        {
            "client_uuid": uuid.uuid4(),
            "channel": "GLOVO",
            "platform_reference": "GL-1",
            "platform_time": dt.time(12, 0),
            "lines": [{"product_id": shop.poulet.pk, "quantity": 1}],
        },
    )[0]
    assert Delivery.objects.get(order=order).mode == "COURSIER_PLATEFORME"
    transitions.apply(order.pk, S.EN_PREPARATION, kitchen_user)
    transitions.apply(order.pk, S.PRETE, kitchen_user)
    transitions.apply(order.pk, S.LIVREE, operator)
    assert Receipt.objects.get(order=order).content["paiements"][0]["moyen"] == "Plateforme"


def test_runs_are_grouped_for_the_courier_screen(ready_order, courier, shop):
    a, b = ready_order(), ready_order()
    transitions.apply(b.pk, S.EN_LIVRAISON, courier)
    groups = services.runs_for(courier)
    assert [o.pk for o in groups["ready"]] == [a.pk]
    assert [o.pk for o in groups["out"]] == [b.pk]


# ------------------------------------------------------------------ caisse
def _deliver_cash(ready_order, courier, quantity=1):
    order = ready_order(quantity=quantity)
    transitions.apply(order.pk, S.EN_LIVRAISON, courier)
    services.complete_delivery(order.pk, courier, method=PaymentMethod.ESPECES)
    return Order.objects.get(pk=order.pk)


def test_cash_position_tracks_collected_and_deposits(ready_order, courier, operator):
    order = _deliver_cash(ready_order, courier)
    assert services.cash_position(courier).pocket == order.total == 7500
    with pytest.raises(services.DeliveryError, match="Plus que"):
        services.record_deposit(courier.pk, 9000, operator)
    services.record_deposit(courier.pk, 5000, operator)
    position = services.cash_position(courier)
    assert (position.collected, position.deposited, position.pocket) == (7500, 5000, 2500)


def test_closing_needs_no_run_in_progress_then_manager_validates(
    ready_order, courier, operator, manager
):
    _deliver_cash(ready_order, courier)
    out = ready_order()
    transitions.apply(out.pk, S.EN_LIVRAISON, courier)
    with pytest.raises(services.DeliveryError, match="en livraison"):
        services.close_cash_session(courier, 7500)
    services.complete_delivery(out.pk, courier, method=PaymentMethod.WAVE, reference="W-77")

    session = services.close_cash_session(courier, 7000)  # 500 F manquants
    assert (session.status, session.difference) == (CashSession.Status.A_VALIDER, -500)
    with pytest.raises(services.DeliveryError, match="Seul le gérant"):
        services.validate_cash_session(session.pk, operator)
    with pytest.raises(services.DeliveryError, match="décision"):
        services.validate_cash_session(session.pk, manager)
    session = services.validate_cash_session(
        session.pk, manager, decision=services.CLOSING_DECISIONS[1]
    )
    assert session.status == CashSession.Status.CLOTUREE
    assert session.validated_by == manager
    assert AuditLog.objects.filter(action=AuditAction.CASH_CLOSING).count() == 2


def test_service_continues_while_closing_awaits_validation(ready_order, courier):
    _deliver_cash(ready_order, courier)
    services.close_cash_session(courier, 7500)
    _deliver_cash(ready_order, courier)  # nouvelle caisse ouverte
    statuses = sorted(CashSession.objects.filter(courier=courier).values_list("status", flat=True))
    assert statuses == ["A_VALIDER", "OUVERTE"]


def test_cash_board_lists_each_courier(ready_order, courier, operator):
    _deliver_cash(ready_order, courier)
    card = next(c for c in services.cash_board() if c["courier"] == courier)
    assert (card["collected"], card["pocket"], card["over_cap"]) == (7500, 7500, False)
