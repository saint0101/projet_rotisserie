"""Écrans du poste de commande : saisie (JSON), aperçu, suivi, détail, annulation (T-16 à T-24)."""

import json
import uuid

import pytest
from django.urls import reverse

from apps.orders.models import Order, OrderStatus
from tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def payload(shop, **extra):
    data = {
        "client_uuid": str(uuid.uuid4()),
        "channel": "TELEPHONE",
        "customer_id": shop.customer.pk,
        "lines": [{"product_id": shop.poulet.pk, "quantity": 2, "option_ids": [shop.attieke.pk]}],
        "payment_method": "WAVE",
        "entry_seconds": 31,
    }
    data.update(extra)
    return data


def post_json(client, url, data):
    return client.post(url, json.dumps(data), content_type="application/json")


def test_entry_screen_renders_channels_grid_and_customer_search(login_as, operator, shop):
    content = login_as(operator).get(reverse("orders:entry")).content.decode()
    for text in (
        "Téléphone",
        "Glovo",
        "Comptoir",
        "Poulet entier",
        "Téléphone du client",
        'id="menu-data"',
        "js/order-entry.js",
    ):
        assert text in content


def test_grid_uses_channel_price(login_as, operator, shop):
    content = login_as(operator).get(reverse("orders:grid"), {"channel": "GLOVO"}).content.decode()
    assert "7 500" in content


def test_preview_returns_server_totals(login_as, operator, shop):
    response = post_json(login_as(operator), reverse("orders:preview"), payload(shop))
    content = response.content.decode()
    assert "14 000" in content  # 2 × (6 500 + 500)
    assert "offerte" not in content
    assert not Order.objects.exists()


def test_preview_shows_readable_error(login_as, operator, shop):
    content = post_json(
        login_as(operator), reverse("orders:preview"), payload(shop, customer_id=None)
    ).content.decode()
    assert "Recherchez ou créez le client" in content
    assert 'data-error-field="customer"' in content


def test_submit_creates_once_even_if_sent_twice(login_as, operator, shop):
    client = login_as(operator)
    data = payload(shop)
    first = post_json(client, reverse("orders:submit"), data)
    second = post_json(client, reverse("orders:submit"), data)  # renvoi après coupure
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["number"] == second.json()["number"] == "001"
    assert Order.objects.count() == 1


def test_submit_error_is_json_with_field(login_as, operator, shop):
    response = post_json(login_as(operator), reverse("orders:submit"), payload(shop, lines=[]))
    assert response.status_code == 400
    assert response.json()["ok"] is False


def test_kitchen_and_courier_cannot_take_orders(login_as, shop):
    for role in ("CUISINE", "LIVREUR"):
        client = login_as(UserFactory(username=f"u-{role}", role=role))
        assert post_json(client, reverse("orders:submit"), payload(shop)).status_code == 403


def test_board_and_detail(login_as, operator, shop):
    client = login_as(operator)
    order_id = post_json(client, reverse("orders:submit"), payload(shop)).json()["id"]
    board = client.get(reverse("orders:board")).content.decode()
    assert "#001" in board
    detail = client.get(reverse("orders:detail", args=[order_id])).content.decode()
    assert "Historique" in detail
    assert "Annuler" in detail
    assert "Modifier" in detail


def test_cancel_from_detail_with_reason(login_as, operator, shop):
    client = login_as(operator)
    order_id = post_json(client, reverse("orders:submit"), payload(shop)).json()["id"]
    client.post(reverse("orders:change_status", args=[order_id]), {"to": "ANNULEE"})
    assert Order.objects.get(pk=order_id).status == OrderStatus.VALIDEE  # motif manquant
    client.post(
        reverse("orders:change_status", args=[order_id]),
        {"to": "ANNULEE", "reason": shop.reasons.cancel.pk},
    )
    assert Order.objects.get(pk=order_id).status == OrderStatus.ANNULEE


def test_late_cancel_with_wrong_manager_code_is_refused(login_as, operator, manager, shop):
    from apps.orders import transitions

    client = login_as(operator)
    order_id = post_json(client, reverse("orders:submit"), payload(shop)).json()["id"]
    transitions.apply(
        order_id, OrderStatus.EN_PREPARATION, UserFactory(username="moussa", role="CUISINE")
    )
    client.post(
        reverse("orders:change_status", args=[order_id]),
        {"to": "ANNULEE", "reason": shop.reasons.cancel.pk, "manager_pin": "0000"},
    )
    assert Order.objects.get(pk=order_id).status == OrderStatus.EN_PREPARATION
    client.post(
        reverse("orders:change_status", args=[order_id]),
        {"to": "ANNULEE", "reason": shop.reasons.cancel.pk, "manager_pin": "7391"},
    )
    assert Order.objects.get(pk=order_id).status == OrderStatus.ANNULEE


def test_edit_screen_and_update(login_as, operator, shop):
    client = login_as(operator)
    order_id = post_json(client, reverse("orders:submit"), payload(shop)).json()["id"]
    page = client.get(reverse("orders:edit", args=[order_id])).content.decode()
    assert '"mode": "edit"' in page
    response = post_json(
        client,
        reverse("orders:submit_update", args=[order_id]),
        {
            **payload(shop, lines=[{"product_id": shop.demi.pk, "quantity": 1}]),
            "reason": "Erreur de saisie",
        },
    )
    assert response.json()["ok"] is True
    assert Order.objects.get(pk=order_id).items_total == 3500


def test_manager_code_is_blocked_after_five_wrong_tries(login_as, operator, manager, shop):
    """Sans limite, un PIN à 4 chiffres se devine en quelques minutes (RG-08, RG-14)."""
    from apps.audit.models import AuditAction, AuditLog
    from apps.orders import transitions

    client = login_as(operator)
    order_id = post_json(client, reverse("orders:submit"), payload(shop)).json()["id"]
    transitions.apply(
        order_id, OrderStatus.EN_PREPARATION, UserFactory(username="moussa", role="CUISINE")
    )
    url = reverse("orders:change_status", args=[order_id])
    cancel = {"to": "ANNULEE", "reason": shop.reasons.cancel.pk}
    for pin in ("0000", "0001", "0002", "0003", "0004"):
        client.post(url, {**cancel, "manager_pin": pin})
    assert AuditLog.objects.filter(
        action=AuditAction.LOGIN_LOCKOUT, target_id=str(operator.pk)
    ).exists()

    # Même le bon code est refusé pendant le blocage.
    response = client.post(url, {**cancel, "manager_pin": "7391"}, follow=True)
    assert "Trop de codes du gérant incorrects" in response.content.decode()
    assert Order.objects.get(pk=order_id).status == OrderStatus.EN_PREPARATION


def test_api_transition_answers_429_when_manager_code_is_blocked(login_as, operator, manager, shop):
    from apps.accounts import services as account_services

    client = login_as(operator)
    order_id = post_json(client, reverse("orders:submit"), payload(shop)).json()["id"]
    for _ in range(5):
        account_services._register_failure("manager_pin", operator)
    response = post_json(
        client,
        f"/api/v1/orders/{order_id}/transition/",
        {"to": "ANNULEE", "reason_id": shop.reasons.cancel.pk, "manager_pin": "7391"},
    )
    assert response.status_code == 429
