"""Machine à états (T-31, CDC §5.2, RG-08, EF-39)."""

import uuid

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.models import AuditAction, AuditLog
from apps.delivery.models import Delivery
from apps.orders import services, transitions
from apps.orders.models import Fulfillment, Order, OrderStatus
from apps.payments.models import PaymentStatus
from tests.factories import UserFactory

pytestmark = pytest.mark.django_db
S = OrderStatus


@pytest.fixture
def kitchen():
    return UserFactory(username="moussa", role="CUISINE")


@pytest.fixture
def courier():
    return UserFactory(username="yacouba", role="LIVREUR")


def new_order(shop, operator, **extra):
    data = {
        "client_uuid": uuid.uuid4(),
        "channel": "TELEPHONE",
        "customer_id": shop.customer.pk,
        "lines": [{"product_id": shop.poulet.pk, "quantity": 1}],
    }
    data.update(extra)
    return services.create_order(operator, data)[0]


def test_kitchen_flow_records_each_time_once(
    shop, operator, kitchen, django_capture_on_commit_callbacks
):
    order = new_order(shop, operator)
    transitions.apply(order.pk, S.EN_PREPARATION, kitchen)
    with django_capture_on_commit_callbacks() as callbacks:
        order = transitions.apply(order.pk, S.PRETE, kitchen)
    assert order.prep_started_at <= order.ready_at
    assert [e.to_status for e in order.events.all()] == [
        S.BROUILLON,
        S.VALIDEE,
        S.EN_PREPARATION,
        S.PRETE,
    ]
    assert order.events.last().actor == kitchen
    assert len(callbacks) == 1  # « Prête » notifiée à l'opérateur


def test_drink_only_order_can_go_straight_to_ready(shop, operator, kitchen):
    drinks = new_order(shop, operator, lines=[{"product_id": shop.bissap.pk, "quantity": 2}])
    order = transitions.apply(drinks.pk, S.PRETE, kitchen)
    assert order.prep_started_at == order.ready_at  # t_debut renseigné s'il manque

    food = new_order(shop, operator)
    with pytest.raises(transitions.TransitionError, match="Commencez d'abord"):
        transitions.apply(food.pk, S.PRETE, kitchen)


@pytest.mark.parametrize(
    ("source", "target"), [(S.VALIDEE, S.LIVREE), (S.VALIDEE, S.EN_LIVRAISON), (S.VALIDEE, S.ECHEC)]
)
def test_forbidden_transitions(shop, operator, manager, source, target):
    order = new_order(shop, operator)
    with pytest.raises(transitions.TransitionError, match="Impossible"):
        transitions.apply(order.pk, target, manager)


def test_roles_are_enforced(shop, operator, courier):
    order = new_order(shop, operator)
    with pytest.raises(transitions.TransitionError, match="Votre rôle"):
        transitions.apply(order.pk, S.EN_PREPARATION, courier)
    with pytest.raises(transitions.TransitionError, match="Votre rôle"):
        transitions.apply(order.pk, S.EN_PREPARATION, operator)


def test_cancel_before_preparation_requires_reason(shop, operator):
    order = new_order(shop, operator)
    with pytest.raises(transitions.TransitionError, match="motif est obligatoire"):
        transitions.apply(order.pk, S.ANNULEE, operator)
    with pytest.raises(transitions.TransitionError, match="Précisez"):
        transitions.apply(order.pk, S.ANNULEE, operator, reason=shop.reasons.other)
    order = transitions.apply(order.pk, S.ANNULEE, operator, reason=shop.reasons.cancel)
    assert order.cancelled_at is not None
    assert (order.cancellation_reason, order.cancelled_by) == (shop.reasons.cancel, operator)
    assert AuditLog.objects.get(action=AuditAction.CANCELLATION).before == {"statut": "Validée"}


def test_after_preparation_only_manager_or_manager_code_cancels(shop, operator, manager, kitchen):
    order = new_order(shop, operator)
    transitions.apply(order.pk, S.EN_PREPARATION, kitchen)
    with pytest.raises(transitions.TransitionError, match="code du gérant"):
        transitions.apply(order.pk, S.ANNULEE, operator, reason=shop.reasons.cancel)
    order = transitions.apply(
        order.pk, S.ANNULEE, operator, reason=shop.reasons.cancel, manager=manager
    )
    assert "code de Akissi Bamba" in order.events.last().note
    assert "code de Akissi Bamba" in AuditLog.objects.get(action=AuditAction.CANCELLATION).reason

    other = new_order(shop, operator)
    transitions.apply(other.pk, S.EN_PREPARATION, kitchen)
    transitions.apply(
        other.pk, S.ANNULEE, manager, reason=shop.reasons.cancel
    )  # le gérant lui-même


def test_final_statuses_are_final(shop, operator):
    order = new_order(shop, operator)
    transitions.apply(order.pk, S.ANNULEE, operator, reason=shop.reasons.cancel)
    with pytest.raises(transitions.TransitionError, match="Impossible"):
        transitions.apply(order.pk, S.VALIDEE, operator)


def test_pickup_is_handed_over_only_when_paid(shop, operator, kitchen):
    order = new_order(shop, operator, fulfillment=Fulfillment.RETRAIT)
    transitions.apply(order.pk, S.EN_PREPARATION, kitchen)
    transitions.apply(order.pk, S.PRETE, kitchen)
    with pytest.raises(transitions.TransitionError, match="Encaissez"):
        transitions.apply(order.pk, S.LIVREE, operator)
    Order.objects.filter(pk=order.pk).update(payment_status=PaymentStatus.PAYE)
    assert transitions.apply(order.pk, S.LIVREE, operator).delivered_at is not None


def test_delivery_flow_with_failure_and_retry(shop, operator, kitchen, courier):
    order = new_order(shop, operator)
    transitions.apply(order.pk, S.EN_PREPARATION, kitchen)
    transitions.apply(order.pk, S.PRETE, kitchen)
    with pytest.raises(transitions.TransitionError, match="mode de livraison"):
        transitions.apply(order.pk, S.EN_LIVRAISON, courier)
    Delivery.objects.create(
        order=order,
        mode="INTERNE",
        courier=courier,
        assigned_at=timezone.now(),
        assigned_by=operator,
    )
    first = transitions.apply(order.pk, S.EN_LIVRAISON, courier).departed_at
    transitions.apply(order.pk, S.ECHEC, courier, reason=shop.reasons.failure)
    again = transitions.apply(order.pk, S.EN_LIVRAISON, operator)  # nouvelle tentative
    assert again.departed_at == first  # 1er départ conservé (Q-23)
    with pytest.raises(transitions.TransitionError, match="Encaissez"):
        transitions.apply(order.pk, S.LIVREE, courier)


def test_timestamps_cannot_be_rewritten_even_by_hand(shop, operator, kitchen):
    order = transitions.apply(new_order(shop, operator).pk, S.EN_PREPARATION, kitchen)
    order.prep_started_at = timezone.now() + timezone.timedelta(hours=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        order.save()


def test_available_actions_follow_role_and_status(shop, operator, manager, kitchen):
    order = new_order(shop, operator)
    assert {t.name for t in transitions.available(order, kitchen)} == {"start", "finish_direct"}
    assert {t.name for t in transitions.available(order, operator)} == {"cancel"}
    order = transitions.apply(order.pk, S.EN_PREPARATION, kitchen)
    assert {t.name for t in transitions.available(order, operator)} == {
        "cancel_late"
    }  # avec le code du gérant
