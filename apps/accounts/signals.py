"""Trace les verrouillages de compte dans le journal d'audit (T-06, T-08)."""

from typing import Any

from axes.signals import user_locked_out
from django.dispatch import receiver

from apps.audit.models import AuditAction
from apps.audit.services import record

from .models import User


@receiver(user_locked_out)
def audit_lockout(sender: Any, request: Any, username: str | None = None, **kwargs: Any) -> None:
    user = User.objects.filter(username=username).first() if username else None
    record(
        None,
        AuditAction.LOGIN_LOCKOUT,
        user,
        reason="5 échecs de connexion",
        request=request,
        target_label=username or "compte inconnu",
    )
