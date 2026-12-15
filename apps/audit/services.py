"""Écriture dans le journal d'audit (EF-55, T-06).

    record(request.user, AuditAction.SETTINGS_CHANGE, obj, before=..., after=..., request=request)

`snapshot(obj, fields)` produit un dict JSON (dates en ISO, décimales en texte) ;
`changes(before, after)` ne garde que les champs modifiés.
"""

import datetime as dt
import decimal
import ipaddress
import uuid
from typing import Any

from django.conf import settings
from django.db import models
from django.http import HttpRequest

from .models import AuditLog


def json_value(value: Any) -> Any:
    if isinstance(value, dt.datetime | dt.date | dt.time):
        return value.isoformat()
    if isinstance(value, decimal.Decimal | uuid.UUID):
        return str(value)
    if isinstance(value, models.Model):
        return str(value)
    return value


def snapshot(obj: models.Model, fields: list[str] | tuple[str, ...]) -> dict[str, Any]:
    return {name: json_value(getattr(obj, name)) for name in fields}


def changes(before: dict[str, Any], after: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    keys = [k for k in after if before.get(k) != after.get(k)]
    return {k: before.get(k) for k in keys}, {k: after[k] for k in keys}


def client_ip(request: HttpRequest | None) -> str | None:
    """IP du client pour l'audit, non falsifiable par le client.

    Chaque proxy ajoute à droite de X-Forwarded-For l'adresse qu'il voit : derrière
    TRUSTED_PROXY_COUNT proxys de confiance, l'IP du client est la N-ième en partant de la
    droite. Ce qui précède (et CF-Connecting-IP si on joint le serveur sans Cloudflare) est
    écrit par le client. Une valeur qui n'est pas une IP est ignorée (elle ferait échouer
    l'enregistrement de l'audit).
    """
    if request is None:
        return None
    candidate = request.META.get("REMOTE_ADDR", "")
    proxies = settings.TRUSTED_PROXY_COUNT
    if proxies > 0:
        hops = [h.strip() for h in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")]
        hops = [h for h in hops if h]
        candidate = hops[-proxies] if len(hops) >= proxies else ""
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def record(
    actor: Any,
    action: str,
    target: models.Model | None = None,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str = "",
    request: HttpRequest | None = None,
    target_label: str = "",
) -> AuditLog:
    workstation = getattr(request, "workstation", None) if request is not None else None
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        target_type=f"{target._meta.app_label}.{target._meta.object_name}"
        if target is not None
        else "",
        target_id=str(target.pk) if target is not None else "",
        target_repr=(target_label or str(target))[:200]
        if (target is not None or target_label)
        else "",
        before=before,
        after=after,
        reason=reason[:200],
        ip_address=client_ip(request),
        workstation=str(workstation) if workstation else "",
    )
