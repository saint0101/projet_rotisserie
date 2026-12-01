"""Temps réel : la cuisine reçoit la commande validée, l'opérateur reçoit « Prête » (EF-09, EF-18)."""

import uuid

import pytest
from asgiref.sync import sync_to_async
from channels.layers import get_channel_layer
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import AnonymousUser

from apps.core import realtime
from apps.orders import services, transitions
from apps.orders.models import OrderStatus
from config.routing import websocket_urlpatterns
from tests.factories import UserFactory


def communicator(screen, user):
    app = URLRouter(websocket_urlpatterns)
    comm = WebsocketCommunicator(app, f"/ws/live/{screen}/")
    comm.scope["user"] = user
    comm.scope["session"] = {}
    return comm


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_anonymous_and_wrong_role_are_refused():
    connected, _ = await communicator("cuisine", AnonymousUser()).connect()
    assert not connected
    courier = await sync_to_async(UserFactory)(username="yacouba", role="LIVREUR")
    connected, _ = await communicator("cuisine", courier).connect()
    assert not connected


@pytest.mark.django_db(transaction=True)
@pytest.mark.asyncio
async def test_kitchen_receives_validated_order_and_operator_receives_ready(shop, operator):
    cook = await sync_to_async(UserFactory)(username="moussa", role="CUISINE")
    kitchen = communicator("cuisine", cook)
    desk = communicator("operateur", operator)
    assert (await kitchen.connect())[0]
    assert (await desk.connect())[0]

    order, _ = await sync_to_async(services.create_order)(
        operator,
        {
            "client_uuid": uuid.uuid4(),
            "channel": "TELEPHONE",
            "customer_id": shop.customer.pk,
            "lines": [{"product_id": shop.bissap.pk, "quantity": 1}],
        },
    )
    message = await kitchen.receive_json_from(timeout=3)  # EF-09 : en 3 s ou moins
    assert (message["event"], message["number"]) == ("order.validated", "001")
    await desk.receive_json_from(timeout=3)

    await sync_to_async(transitions.apply)(order.pk, OrderStatus.PRETE, cook)
    ready = await desk.receive_json_from(timeout=3)  # EF-18 : « Prête » en 3 s ou moins
    assert ready["ready"] is True
    await kitchen.disconnect()
    await desk.disconnect()


def test_broadcast_survives_channel_layer_failure(
    db, monkeypatch, django_capture_on_commit_callbacks
):
    layer = get_channel_layer()

    async def broken(*args, **kwargs):
        raise ConnectionError("Redis indisponible")

    monkeypatch.setattr(layer, "group_send", broken)
    with django_capture_on_commit_callbacks(execute=True):
        realtime.broadcast("order.status", order_id=1)  # ne lève pas : la saisie continue
