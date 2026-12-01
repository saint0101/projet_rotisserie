"""Écrans de livraison : application livreur, affectation au poste, caisses (T-32 à T-36)."""

import pytest
from django.urls import reverse

from apps.core.utils import format_fcfa
from apps.delivery.models import CashSession, Delivery
from apps.orders import transitions
from apps.orders.models import Order, OrderStatus
from apps.payments.models import PaymentStatus
from tests.factories import UserFactory

pytestmark = pytest.mark.django_db
S = OrderStatus


# ------------------------------------------------------------------ application livreur
def test_courier_sees_his_runs_and_cash(login_as, courier, ready_order):
    order = ready_order()
    content = login_as(courier).get(reverse("delivery:home")).content.decode()
    assert f"#{order.short_number}" in content
    assert "Je pars" in content
    assert "À encaisser" in content
    assert 'data-live="livreur"' in content


def test_courier_run_screen_shows_address_call_and_amount(login_as, courier, ready_order, shop):
    order = ready_order()
    content = login_as(courier).get(reverse("delivery:run", args=[order.pk])).content.decode()
    assert "Riviera 3" in content
    assert "Portail vert" in content
    assert 'href="tel:+2250707123456"' in content
    assert format_fcfa(7500) in content
    assert "Partie" in content


def test_courier_cannot_open_someone_elses_run(login_as, ready_order):
    stranger = UserFactory(username="didier", role="LIVREUR")
    order = ready_order()
    client = login_as(stranger)
    assert client.get(reverse("delivery:run", args=[order.pk])).status_code == 404
    assert client.post(reverse("delivery:depart", args=[order.pk])).status_code == 404


def test_courier_departs_then_delivers_with_cash(login_as, courier, ready_order):
    order = ready_order()
    client = login_as(courier)
    client.post(reverse("delivery:depart_all"))
    assert Order.objects.get(pk=order.pk).status == S.EN_LIVRAISON
    response = client.post(
        reverse("delivery:deliver", args=[order.pk]),
        {"method": "ESPECES", "cash_received": "10 000"},
    )
    assert response.status_code == 302
    order.refresh_from_db()
    assert (order.status, order.payment_status) == (S.LIVREE, PaymentStatus.PAYE)
    assert "rendu" in order.payments.get().note
    cash = client.get(reverse("delivery:cash")).content.decode()
    assert format_fcfa(7500) in cash
    assert "Clôturer ma caisse" in cash


def test_courier_mobile_money_without_reference_is_refused(login_as, courier, ready_order):
    order = ready_order()
    transitions.apply(order.pk, S.EN_LIVRAISON, courier)
    client = login_as(courier)
    response = client.post(reverse("delivery:deliver", args=[order.pk]), {"method": "WAVE"})
    assert response.url == reverse("delivery:run", args=[order.pk])
    assert Order.objects.get(pk=order.pk).status == S.EN_LIVRAISON


def test_courier_declares_a_failure_with_a_reason(login_as, courier, ready_order, shop):
    order = ready_order()
    transitions.apply(order.pk, S.EN_LIVRAISON, courier)
    client = login_as(courier)
    assert "Pourquoi" in client.get(reverse("delivery:fail", args=[order.pk])).content.decode()
    client.post(reverse("delivery:fail", args=[order.pk]), {"reason": shop.reasons.failure.pk})
    assert Order.objects.get(pk=order.pk).status == S.ECHEC


def test_courier_closes_his_cash(login_as, courier, ready_order):
    order = ready_order()
    client = login_as(courier)
    client.post(reverse("delivery:depart", args=[order.pk]))
    client.post(reverse("delivery:deliver", args=[order.pk]), {"method": "ESPECES"})
    client.post(reverse("delivery:close_cash"), {"remitted": "7000"})
    session = CashSession.objects.get(courier=courier)
    assert (session.status, session.difference) == (CashSession.Status.A_VALIDER, -500)


def test_operator_cannot_open_the_courier_app(login_as, operator):
    assert login_as(operator).get(reverse("delivery:home")).status_code == 403


# ------------------------------------------------------------------ poste opérateur
def test_operator_assigns_a_courier_from_the_order_detail(login_as, operator, courier, ready_order):
    order = ready_order(assign=False)
    client = login_as(operator)
    content = client.get(reverse("orders:detail", args=[order.pk])).content.decode()
    assert "Mode de livraison" in content
    assert "Yacouba Sylla" in content
    assert "suggéré" in content
    client.post(reverse("delivery:assign", args=[order.pk]), {"mode": f"INTERNE:{courier.pk}"})
    assert Delivery.objects.get(order=order).courier == courier
    client.post(
        reverse("delivery:assign", args=[order.pk]),
        {"mode": "COURSIER_YANGO", "yango_cost": "1 500"},
    )
    assert Delivery.objects.get(order=order).yango_cost == 1500


def test_operator_marks_departure_and_failure_from_detail(login_as, operator, ready_order, shop):
    order = ready_order()
    client = login_as(operator)
    content = client.get(reverse("orders:detail", args=[order.pk])).content.decode()
    assert "Partie" in content
    assert "Encaisser" in content
    assert "Remettre au client" not in content  # livreur interne : pas de remise directe
    client.post(reverse("orders:change_status", args=[order.pk]), {"to": "EN_LIVRAISON"})
    client.post(
        reverse("orders:change_status", args=[order.pk]),
        {"to": "ECHEC", "reason": shop.reasons.failure.pk},
    )
    assert Order.objects.get(pk=order.pk).status == S.ECHEC
    content = client.get(reverse("orders:detail", args=[order.pk])).content.decode()
    assert "Nouvelle tentative" in content
    assert "Client injoignable" in content


# ------------------------------------------------------------------ caisses
def _cash_delivered(client_courier, ready_order):
    order = ready_order()
    client_courier.post(reverse("delivery:depart", args=[order.pk]))
    client_courier.post(reverse("delivery:deliver", args=[order.pk]), {"method": "ESPECES"})
    return order


def test_operator_records_a_deposit(login_as, client, operator, courier, ready_order):
    _cash_delivered(login_as(courier), ready_order)
    client.logout()
    staff = login_as(operator)
    board = staff.get(reverse("cash:board")).content.decode()
    assert "Yacouba Sylla" in board
    assert "Enregistrer le dépôt" in board
    assert "Valider la clôture" not in board
    staff.post(reverse("cash:deposit"), {"courier": courier.pk, "amount": "5000"})
    assert CashSession.objects.get(courier=courier).remitted_amount == 5000


def test_manager_validates_a_closing_with_a_gap(login_as, client, manager, courier, ready_order):
    _cash_delivered(login_as(courier), ready_order)
    login_as(courier).post(reverse("delivery:close_cash"), {"remitted": "7000"})
    client.logout()
    boss = login_as(manager)
    session = CashSession.objects.get(courier=courier)
    board = boss.get(reverse("cash:board")).content.decode()
    assert "Décision sur l" in board
    assert format_fcfa(-500) in board
    boss.post(reverse("cash:validate", args=[session.pk]), {})
    assert CashSession.objects.get(pk=session.pk).status == CashSession.Status.A_VALIDER
    boss.post(
        reverse("cash:validate", args=[session.pk]), {"decision": "Erreur de monnaie acceptée"}
    )
    assert CashSession.objects.get(pk=session.pk).status == CashSession.Status.CLOTUREE


def test_operator_cannot_validate_a_closing(login_as, client, operator, courier, ready_order):
    _cash_delivered(login_as(courier), ready_order)
    login_as(courier).post(reverse("delivery:close_cash"), {"remitted": "7500"})
    client.logout()
    session = CashSession.objects.get(courier=courier)
    response = login_as(operator).post(reverse("cash:validate", args=[session.pk]))
    assert response.status_code == 403


def test_kitchen_has_no_access_to_cash(login_as, kitchen_user):
    assert login_as(kitchen_user).get(reverse("cash:board")).status_code == 403
