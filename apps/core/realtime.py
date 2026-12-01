"""Diffusion temps réel (Channels) : cuisine, postes opérateurs et livreurs (EF-09, EF-18, T-22, T-27).

Toujours APRÈS le commit de la transaction (`transaction.on_commit`) : un écran n'affiche
jamais une commande qui n'existe pas encore en base. Une coupure du serveur Redis ne doit
pas bloquer la saisie : l'erreur est journalisée, les écrans se rafraîchissent aussi seuls.
"""

import logging
from typing import Any

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

logger = logging.getLogger(__name__)

KITCHEN = "kitchen"
OPERATORS = "operators"
COURIERS = "couriers"
ALL_GROUPS = (KITCHEN, OPERATORS, COURIERS)


def _send(groups: tuple[str, ...], payload: dict[str, Any]) -> None:
    layer = get_channel_layer()
    if layer is None:
        return
    for group in groups:
        try:
            async_to_sync(layer.group_send)(group, {"type": "live.event", **payload})
        except Exception:  # Redis indisponible : les écrans se rattrapent par rafraîchissement
            logger.exception("Diffusion temps réel impossible (%s)", payload.get("event"))


def broadcast(event: str, *, groups: tuple[str, ...] = ALL_GROUPS, **data: Any) -> None:
    payload = {"event": event, **data}
    transaction.on_commit(lambda: _send(groups, payload))
