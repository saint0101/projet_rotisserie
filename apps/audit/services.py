"""Écriture dans le journal d'audit (EF-55, T-06).

    record(request.user, AuditAction.SETTINGS_CHANGE, obj, before=..., after=..., request=request)

`snapshot(obj, fields)` produit un dict JSON (dates en ISO, décimales en texte) ;
`changes(before, after)` ne garde que les champs modifiés.
"""

import datetime as dt
import decimal
import uuid
from typing import Any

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
    if request is None:
        return None
    # Derrière Cloudflare puis Nginx : l'IP réelle est dans CF-Connecting-IP / X-Forwarded-For.
    forwarded = request.META.get("HTTP_CF_CONNECTING_IP") or request.META.get(
        "HTTP_X_FORWARDED_FOR", ""
    )
    ip = forwarded.split(",")[0].strip() or request.META.get("REMOTE_ADDR")
    return ip or None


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
