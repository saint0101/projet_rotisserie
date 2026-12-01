"""WebSocket des écrans en direct : /ws/live/cuisine/, /ws/live/operateur/ et /ws/live/livreur/.

Le serveur n'envoie que de petits événements ({event, order_id, number, status…}) ;
l'écran recharge alors le fragment HTML concerné (HTMX). Accès selon la matrice des droits.
"""

from typing import Any

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.models import Device

from apps.accounts.permissions import has_perm
from apps.core import realtime

SCREENS = {
    "cuisine": (realtime.KITCHEN, "zone.cuisine"),
    "operateur": (realtime.OPERATORS, "zone.operateur"),
    "livreur": (realtime.COURIERS, "zone.livreur"),
}


class LiveConsumer(AsyncJsonWebsocketConsumer):
    group: str | None = None

    async def connect(self) -> None:
        screen = self.scope["url_route"]["kwargs"]["screen"]
        if screen not in SCREENS:
            await self.close(code=4404)
            return
        group, permission = SCREENS[screen]
        user = self.scope.get("user")
        if user is None or not await database_sync_to_async(self._allowed)(user, permission):
            await self.close(code=4403)
            return
        self.group = group
        await self.channel_layer.group_add(group, self.channel_name)
        await self.accept()

    def _allowed(self, user: Any, permission: str) -> bool:
        """has_perm, avec la 2FA du gérant lue dans la session (OTPMiddleware ne couvre que HTTP)."""
        if getattr(user, "is_authenticated", False) and user.role == "GERANT":
            device_id = self.scope.get("session", {}).get(DEVICE_ID_SESSION_KEY)
            device = Device.from_persistent_id(device_id) if device_id else None
            verified = device is not None and device.user_id == user.pk
            user.is_verified = lambda: verified
        return has_perm(user, permission)

    async def disconnect(self, code: int) -> None:
        if self.group:
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def live_event(self, message: dict[str, Any]) -> None:
        await self.send_json({k: v for k, v in message.items() if k != "type"})
