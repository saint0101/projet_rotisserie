"""Règles métier des comptes : création, PIN, verrouillage (T-04, T-08).

Toute modification d'un compte est tracée dans le journal d'audit (action USER_CHANGE).
"""

import secrets
from typing import Any

from axes.models import AccessAttempt
from axes.utils import reset as axes_reset
from django.conf import settings
from django.db import transaction
from django.http import HttpRequest
from django.utils.text import slugify

from apps.audit.models import AuditAction
from apps.audit.services import changes, record, snapshot

from .models import PIN_LENGTH, Role, User

USER_AUDIT_FIELDS = ("username", "first_name", "last_name", "role", "phone", "is_active")

# PIN trop évidents refusés lorsqu'une personne choisit son code.
WEAK_PINS = {
    "0000",
    "1111",
    "2222",
    "3333",
    "4444",
    "5555",
    "6666",
    "7777",
    "8888",
    "9999",
    "1234",
    "4321",
    "0123",
}


class PinError(ValueError):
    pass


def generate_temporary_pin() -> str:
    """PIN provisoire aléatoire, jamais trivial."""
    while True:
        pin = "".join(secrets.choice("0123456789") for _ in range(PIN_LENGTH))
        if pin not in WEAK_PINS:
            return pin


def validate_new_pin(pin: str) -> None:
    if len(pin) != PIN_LENGTH or not pin.isdigit():
        raise PinError(f"Le code doit comporter {PIN_LENGTH} chiffres.")
    if pin in WEAK_PINS:
        raise PinError("Ce code est trop facile à deviner. Choisissez-en un autre.")


def unique_username(first_name: str, last_name: str) -> str:
    base = slugify(first_name or last_name).replace("-", "") or "utilisateur"
    username, n = base, 1
    while User.objects.filter(username=username).exists():
        n += 1
        username = f"{base}{n}"
    return username


@transaction.atomic
def create_user(
    actor: User, data: dict[str, Any], *, request: HttpRequest | None = None
) -> tuple[User, str]:
    """Crée un compte et renvoie (utilisateur, PIN provisoire à communiquer une seule fois).

    Le gérant reçoit en plus un mot de passe provisoire (sa 2FA s'active à la 1re connexion).
    """
    user = User(
        username=data.get("username")
        or unique_username(data["first_name"], data.get("last_name", "")),
        first_name=data["first_name"],
        last_name=data.get("last_name", ""),
        role=data["role"],
        phone=data.get("phone", ""),
        color=data.get("color") or "#842719",
    )
    secret = generate_temporary_pin()
    if user.role == Role.GERANT:
        secret = secrets.token_urlsafe(9)
        user.set_password(secret)
    else:
        user.set_unusable_password()
        user.set_pin(secret, temporary=True)
    user.save()
    record(
        actor,
        AuditAction.USER_CHANGE,
        user,
        after=snapshot(user, USER_AUDIT_FIELDS),
        reason="Création",
        request=request,
    )
    return user, secret


@transaction.atomic
def update_user(
    actor: User, user: User, data: dict[str, Any], *, request: HttpRequest | None = None
) -> User:
    before = snapshot(user, USER_AUDIT_FIELDS)
    for field in ("first_name", "last_name", "role", "phone", "color"):
        if field in data:
            setattr(user, field, data[field])
    user.save()
    old, new = changes(before, snapshot(user, USER_AUDIT_FIELDS))
    if new:
        record(
            actor,
            AuditAction.USER_CHANGE,
            user,
            before=old,
            after=new,
            reason="Modification",
            request=request,
        )
    return user


@transaction.atomic
def reset_pin(actor: User, user: User, *, request: HttpRequest | None = None) -> str:
    """Nouveau PIN provisoire (valable 24 h, à changer à la connexion) ; débloque le compte."""
    if user.role == Role.GERANT:
        raise PinError("Le gérant se connecte avec son mot de passe et sa double authentification.")
    pin = generate_temporary_pin()
    user.set_pin(pin, temporary=True)
    user.save(update_fields=["pin_hash", "pin_set_at", "must_change_pin"])
    axes_reset(username=user.username)
    record(actor, AuditAction.USER_CHANGE, user, reason="PIN réinitialisé", request=request)
    return pin


@transaction.atomic
def change_own_pin(user: User, new_pin: str, *, request: HttpRequest | None = None) -> None:
    validate_new_pin(new_pin)
    if user.check_pin(new_pin):
        raise PinError("Choisissez un code différent du code provisoire.")
    user.set_pin(new_pin, temporary=False)
    user.save(update_fields=["pin_hash", "pin_set_at", "must_change_pin"])
    record(user, AuditAction.USER_CHANGE, user, reason="PIN personnel défini", request=request)


@transaction.atomic
def set_active(
    actor: User, user: User, active: bool, *, request: HttpRequest | None = None
) -> None:
    if user == actor and not active:
        raise PermissionError("Vous ne pouvez pas désactiver votre propre compte.")
    before = snapshot(user, ("is_active",))
    user.is_active = active
    user.save(update_fields=["is_active"])
    record(
        actor,
        AuditAction.USER_CHANGE,
        user,
        before=before,
        after={"is_active": active},
        reason="Réactivation" if active else "Désactivation",
        request=request,
    )


def is_locked(username: str) -> bool:
    return AccessAttempt.objects.filter(
        username=username, failures_since_start__gte=settings.AXES_FAILURE_LIMIT
    ).exists()


def locked_usernames() -> set[str]:
    names = AccessAttempt.objects.filter(
        failures_since_start__gte=settings.AXES_FAILURE_LIMIT
    ).values_list("username", flat=True)
    return {name for name in names if name}


@transaction.atomic
def unlock(actor: User, user: User, *, request: HttpRequest | None = None) -> None:
    axes_reset(username=user.username)
    record(actor, AuditAction.USER_CHANGE, user, reason="Compte déverrouillé", request=request)


def check_manager_pin(pin: str) -> User | None:
    """Validation d'une action « CODE » sur un poste (remise, annulation…) : renvoie le gérant
    dont le PIN correspond. Utilisé à partir de la phase 4."""
    for manager in User.objects.filter(role=Role.GERANT, is_active=True).exclude(pin_hash=""):
        if manager.check_pin(pin):
            return manager
    return None
