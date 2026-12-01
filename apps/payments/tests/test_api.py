"""API livraison, paiements et justificatifs (phase 5)."""

import pytest

from apps.delivery.models import Delivery
from apps.receipts.models import Receipt

pytestmark = pytest.mark.django_db


def test_assign_pay_and_attach_fiscal_number_through_the_api(
    login_as, operator, courier, ready_order
):
    order = ready_order(assign=False)
    client = login_as(operator)
    r = client.post(
        f"/api/v1/delivery/orders/{order.pk}/assign/",
        {"mode": "INTERNE", "courier_id": courier.pk},
        content_type="application/json",
    )
    assert r.status_code == 200
    assert Delivery.objects.get(order=order).courier == courier

    r = client.post(
        f"/api/v1/payments/orders/{order.pk}/", {"method": "WAVE"}, content_type="application/json"
    )
    assert r.status_code == 400
    assert "référence" in r.json()["detail"]
    r = client.post(
        f"/api/v1/payments/orders/{order.pk}/",
        {"method": "WAVE", "reference": "W-1"},
        content_type="application/json",
    )
    assert r.status_code == 201
    assert r.json()["reference"] == "W-1"

    receipt = Receipt.objects.get(order=order)
    assert [x["id"] for x in client.get("/api/v1/receipts/pending/").json()] == [receipt.pk]
    r = client.post(
        f"/api/v1/receipts/{receipt.pk}/fiscal/",
        {"fiscal_type": "FNE", "fiscal_number": "FNE-1"},
        content_type="application/json",
    )
    assert r.status_code == 200
    assert client.get("/api/v1/receipts/pending/").json() == []


def test_courier_runs_api_lists_only_his_runs(login_as, courier, ready_order):
    order = ready_order()
    data = login_as(courier).get("/api/v1/delivery/runs/").json()
    assert [r["id"] for r in data["ready"]] == [order.pk]
    assert data["ready"][0]["customer_phone"] == "0707123456"


def test_courier_cannot_record_payments_through_the_api(login_as, courier, ready_order):
    order = ready_order()
    r = login_as(courier).post(
        f"/api/v1/payments/orders/{order.pk}/",
        {"method": "ESPECES"},
        content_type="application/json",
    )
    assert r.status_code == 403
