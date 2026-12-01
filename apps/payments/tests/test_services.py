"""Encaissements (T-38, T-39, EF-27, EF-28, RG-07, RG-15)."""

import pytest

from apps.audit.models import AuditAction, AuditLog
from apps.delivery.models import CashSession
from apps.orders import transitions
from apps.orders.models import Order, OrderStatus
from apps.payments.models import Payment, PaymentMethod, PaymentStatus
from apps.payments.services import PaymentError, cash_refusal, record_payment, waive_payment
from apps.receipts.models import Receipt

pytestmark = pytest.mark.django_db
S = OrderStatus


def test_mobile_money_requires_a_reference(ready_order, operator):
    order = ready_order()
    with pytest.raises(PaymentError, match="référence"):
        record_payment(order.pk, operator, method=PaymentMethod.WAVE)


def test_mobile_payment_marks_order_paid_audits_and_issues_receipt(ready_order, operator):
    order = ready_order()
    payment = record_payment(order.pk, operator, method=PaymentMethod.WAVE, reference=" wv 123a ")
    order.refresh_from_db()
    assert payment.reference == "WV123A"
    assert payment.amount == order.total == 7500
    assert (order.payment_method, order.payment_status) == (PaymentMethod.WAVE, PaymentStatus.PAYE)
    assert AuditLog.objects.filter(action=AuditAction.PAYMENT, target_id=str(order.pk)).exists()
    assert Receipt.objects.get(order=order).number == 1


def test_a_reference_is_used_only_once(ready_order, operator):
    first, second = ready_order(), ready_order()
    record_payment(first.pk, operator, method=PaymentMethod.ORANGE_MONEY, reference="OM-1")
    with pytest.raises(PaymentError, match="déjà servi"):
        record_payment(second.pk, operator, method=PaymentMethod.MTN_MOMO, reference="om-1")
    assert Order.objects.get(pk=second.pk).payment_status == PaymentStatus.A_PAYER


def test_an_order_is_paid_only_once(ready_order, operator):
    order = ready_order()
    record_payment(order.pk, operator, method=PaymentMethod.ESPECES)
    with pytest.raises(PaymentError, match="déjà payée"):
        record_payment(order.pk, operator, method=PaymentMethod.ESPECES)
    assert Payment.objects.filter(order=order).count() == 1


def test_cash_above_the_cap_per_order_is_refused(ready_order, operator, shop):
    order = ready_order(quantity=5)  # 32 500 F CFA > plafond de 30 000
    assert "paiement mobile" in cash_refusal(order)
    with pytest.raises(PaymentError, match="paiement mobile"):
        record_payment(order.pk, operator, method=PaymentMethod.ESPECES)


def test_cash_received_below_total_is_refused_and_change_is_noted(ready_order, operator):
    order = ready_order()
    with pytest.raises(PaymentError, match="insuffisant"):
        record_payment(order.pk, operator, method=PaymentMethod.ESPECES, cash_received=5000)
    payment = record_payment(order.pk, operator, method=PaymentMethod.ESPECES, cash_received=10000)
    assert "rendu" in payment.note


def test_new_customer_rule_requires_mobile_payment(ready_order, operator, shop):
    shop.settings.mobile_payment_required_for_new_customers = True
    shop.settings.save()
    order = ready_order()
    assert "Nouveau client" in cash_refusal(order)
    ready_order()  # 2e commande : le client n'est plus nouveau pour celle-ci
    assert cash_refusal(Order.objects.order_by("-pk").first()) is None


def test_platform_orders_are_paid_on_the_platform_only(ready_order, operator):
    order = ready_order()
    with pytest.raises(PaymentError, match="Plateforme"):
        record_payment(order.pk, operator, method=PaymentMethod.PLATEFORME)


def test_courier_cash_goes_into_his_cash_session(ready_order, operator, courier):
    order = ready_order()
    transitions.apply(order.pk, S.EN_LIVRAISON, courier)
    payment = record_payment(order.pk, courier, method=PaymentMethod.ESPECES)
    session = CashSession.objects.get(courier=courier, status=CashSession.Status.OUVERTE)
    assert payment.collected_by_courier == courier
    assert payment.cash_session == session
    assert session.expected_amount == order.total


def test_courier_cannot_collect_for_someone_else(ready_order, operator, courier):
    from tests.factories import UserFactory

    other = UserFactory(username="didier", role="LIVREUR")
    order = ready_order()
    transitions.apply(order.pk, S.EN_LIVRAISON, courier)
    with pytest.raises(PaymentError, match="pas confiée"):
        record_payment(order.pk, other, method=PaymentMethod.ESPECES)


def test_kitchen_cannot_record_a_payment(ready_order, kitchen_user):
    order = ready_order()
    with pytest.raises(PaymentError, match="rôle"):
        record_payment(order.pk, kitchen_user, method=PaymentMethod.ESPECES)


def test_waiver_needs_a_reason_and_allows_delivery(ready_order, operator, courier, shop):
    order = ready_order()
    transitions.apply(order.pk, S.EN_LIVRAISON, courier)
    with pytest.raises(PaymentError, match="motif"):
        waive_payment(order.pk, operator, reason=shop.reasons.cancel)
    waive_payment(order.pk, operator, reason=shop.reasons.waiver)
    delivered = transitions.apply(order.pk, S.LIVREE, courier)
    assert delivered.status == S.LIVREE
    assert not Receipt.objects.filter(order=order).exists()  # rien encaissé : pas de justificatif
    assert AuditLog.objects.filter(action=AuditAction.PAYMENT, reason__icontains="Offert").exists()
