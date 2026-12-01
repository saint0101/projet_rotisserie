"""Routes WebSocket (Channels)."""

from django.urls import URLPattern, path

from apps.orders.consumers import LiveConsumer

websocket_urlpatterns: list[URLPattern] = [
    path("ws/live/<str:screen>/", LiveConsumer.as_asgi()),
]
