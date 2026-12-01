"""Matrice des droits : source unique, appliquée aux vues HTML et à l'API (EF-54, T-04).

Chaque permission liste les rôles autorisés. « CODE » signifie : autorisé sur le poste
seulement avec le PIN du gérant (remise, annulation après préparation…).
Toute modification de cette matrice passe par le prestataire (maquette, écran Utilisateurs).
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import wraps
from typing import Any

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from .models import Role

GER, OPE, CUI, LIV = Role.GERANT, Role.OPERATEUR, Role.CUISINE, Role.LIVREUR
CODE = "CODE"  # autorisé avec le PIN du gérant


@dataclass(frozen=True)
class Perm:
    label: str
    group: str
    roles: frozenset[str]
    with_manager_code: frozenset[str] = frozenset()


def _p(label: str, group: str, roles: set[str], code: set[str] | None = None) -> Perm:
    return Perm(label, group, frozenset(roles), frozenset(code or ()))


PERMISSIONS: dict[str, Perm] = {
    # Espaces (écrans)
    "zone.operateur": _p("Poste de commande", "Espaces", {GER, OPE}),
    "zone.cuisine": _p("Écran cuisine", "Espaces", {GER, CUI}),
    "zone.livreur": _p("Application livreur", "Espaces", {LIV}),
    "zone.gerant": _p("Espace gérant", "Espaces", {GER}),
    # Commandes
    "orders.create": _p("Saisir et valider une commande", "Commandes", {GER, OPE}),
    "orders.edit_before_prep": _p(
        "Modifier / annuler avant préparation (motif)", "Commandes", {GER, OPE}
    ),
    "orders.cancel_after_prep": _p(
        "Annuler après le début de préparation", "Commandes", {GER}, code={OPE}
    ),
    "orders.discount": _p("Accorder une remise", "Commandes", {GER}, code={OPE}),
    "orders.reenter": _p("Ressaisir des bons papier (mode dégradé)", "Commandes", {GER, OPE}),
    # Production
    "kitchen.progress": _p("Commencer / terminer une préparation", "Production", {GER, CUI}),
    "catalog.sold_out": _p("Marquer un produit épuisé", "Production", {GER, OPE, CUI}),
    # Livraison et paiements
    "delivery.assign": _p("Choisir le mode et le livreur", "Livraison", {GER, OPE}),
    "delivery.run": _p("Partir, livrer, signaler un échec", "Livraison", {LIV, OPE}),
    "payments.record": _p("Confirmer un paiement (référence)", "Paiements", {GER, OPE}),
    "payments.collect_cash": _p("Encaisser des espèces à la livraison", "Paiements", {LIV}),
    "cash.deposit": _p("Recevoir un dépôt d'espèces d'un livreur", "Paiements", {GER, OPE}),
    "cash.close": _p("Valider la clôture d'une caisse livreur", "Paiements", {GER}),
    "receipts.send": _p("Envoyer le justificatif, rattacher le RNE/FNE", "Paiements", {GER, OPE}),
    # Gestion
    "catalog.manage": _p("Gérer le catalogue et les prix", "Gestion", {GER}),
    "customers.manage": _p("Créer et modifier les fiches clients", "Gestion", {GER, OPE}),
    "customers.privacy": _p("Exporter ou anonymiser les données d'un client", "Gestion", {GER}),
    "settings.manage": _p("Paramètres (zones, seuils, horaires, messages)", "Gestion", {GER}),
    "users.manage": _p("Utilisateurs, PIN, déverrouillage", "Gestion", {GER}),
    "audit.view": _p("Consulter le journal d'audit", "Gestion", {GER}),
    "exports.run": _p("Exporter les données", "Gestion", {GER}),
    "dashboard.view": _p("Tableau de bord et KPI", "Gestion", {GER}),
}

ROLE_HOME = {
    Role.GERANT: "dashboard:home",
    Role.OPERATEUR: "orders:home",
    Role.CUISINE: "kitchen:home",
    Role.LIVREUR: "delivery:home",
}


def role_has_perm(role: str, code: str) -> bool:
    return role in PERMISSIONS[code].roles


def role_allows(user: Any, code: str) -> bool:
    """Contrôle métier (services) : rôle et compte actif. La 2FA du gérant est vérifiée à l'entrée
    des écrans et de l'API (has_perm), pas dans les règles métier."""
    return bool(getattr(user, "is_active", False)) and role_has_perm(
        getattr(user, "role", ""), code
    )


def has_perm(user: Any, code: str) -> bool:
    """Le gérant doit en plus avoir validé sa double authentification (T-08)."""
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return False
    if not role_has_perm(user.role, code):
        return False
    return not needs_otp(user)


def needs_otp(user: Any) -> bool:
    """Un gérant connecté mais pas encore vérifié par TOTP."""
    is_verified = getattr(user, "is_verified", None)
    return user.role == Role.GERANT and not (callable(is_verified) and is_verified())


def matrix_rows() -> list[dict[str, Any]]:
    """Lignes de la matrice pour l'écran Utilisateurs (lecture seule)."""
    roles = [Role.GERANT, Role.OPERATEUR, Role.CUISINE, Role.LIVREUR]
    rows = []
    for code, perm in PERMISSIONS.items():
        cells = [
            "oui" if r in perm.roles else (CODE if r in perm.with_manager_code else "")
            for r in roles
        ]
        rows.append({"code": code, "label": perm.label, "group": perm.group, "cells": cells})
    return rows


# ------------------------------------------------------------------ vues HTML
def permission_required(code: str) -> Callable:
    """Décorateur de vue : connexion exigée, 2FA pour le gérant, puis contrôle de la matrice."""

    def decorator(view: Callable[..., HttpResponse]) -> Callable[..., HttpResponse]:
        @wraps(view)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
            user = request.user
            if not user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if needs_otp(user):
                return redirect("accounts:otp_verify")
            if not has_perm(user, code):
                raise PermissionDenied(f"Accès réservé : {PERMISSIONS[code].label}.")
            return view(request, *args, **kwargs)

        wrapper.required_permission = code  # type: ignore[attr-defined]
        return wrapper

    return decorator


# ------------------------------------------------------------------------ API
class HasRolePermission(BasePermission):
    """Permission DRF : la vue déclare `required_permission = "<code>"`."""

    message = "Votre rôle ne permet pas cette action."

    def has_permission(self, request: Request, view: APIView) -> bool:
        code = getattr(view, "required_permission", None)
        if code is None:
            return False
        return has_perm(request.user, code)
