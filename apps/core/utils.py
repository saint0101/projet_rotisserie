"""Petits utilitaires partagés (dates de service, montants)."""

import datetime as dt

from django.utils import timezone


def service_date(moment: dt.datetime | None = None) -> dt.date:
    """Date de service à Abidjan (sert au numéro court du jour et aux KPI)."""
    return timezone.localdate(moment or timezone.now())


def format_fcfa(amount: int) -> str:
    """12500 → « 12 500 F CFA » (espace fine insécable comme séparateur de milliers)."""
    return f"{amount:,}".replace(",", " ") + " F CFA"


def normalize_phone(raw: str) -> str:
    """Garde uniquement les chiffres ; retire l'indicatif +225 / 00225 s'il est présent."""
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) == 13 and digits.startswith("225"):
        digits = digits[3:]
    elif len(digits) == 15 and digits.startswith("00225"):
        digits = digits[5:]
    return digits
