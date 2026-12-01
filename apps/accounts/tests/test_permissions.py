"""Matrice des droits appliquée aux écrans et à l'API (EF-54, T-04)."""

import pytest
from django.urls import reverse

from apps.accounts.models import Role
from apps.accounts.permissions import PERMISSIONS, has_perm, matrix_rows
from tests.factories import UserFactory

pytestmark = pytest.mark.django_db

SCREENS = {
    "orders:home": {Role.GERANT, Role.OPERATEUR},
    "kitchen:home": {Role.GERANT, Role.CUISINE},
    "delivery:home": {Role.LIVREUR},
    "dashboard:home": {Role.GERANT},
    "settings_app:edit": {Role.GERANT},
    "accounts:user_list": {Role.GERANT},
    "audit:list": {Role.GERANT},
    "exports:index": {Role.GERANT},
}


@pytest.mark.parametrize("role", [r.value for r in Role])
@pytest.mark.parametrize("url_name", list(SCREENS))
def test_each_role_reaches_only_its_screens(login_as, role, url_name):
    client = login_as(UserFactory(username=f"user-{role}", role=role))
    response = client.get(reverse(url_name))
    expected = 200 if role in SCREENS[url_name] else 403
    assert response.status_code == expected, f"{role} → {url_name}"


@pytest.mark.parametrize("url_name", list(SCREENS))
def test_anonymous_visitors_are_sent_to_login(client, url_name):
    response = client.get(reverse(url_name))
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("accounts:login"))


def test_manager_without_2fa_has_no_permission(login_as, manager):
    login_as(manager, otp=False)
    assert not has_perm(manager, "settings.manage")


def test_inactive_user_has_no_permission():
    user = UserFactory(role=Role.OPERATEUR, is_active=False)
    assert not has_perm(user, "orders.create")


def test_manager_code_actions_are_shown_in_matrix():
    rows = {r["code"]: r["cells"] for r in matrix_rows()}
    # colonnes : gérant, opérateur, cuisine, livreur
    assert rows["orders.discount"] == ["oui", "CODE", "", ""]
    assert rows["orders.cancel_after_prep"][1] == "CODE"
    assert rows["catalog.sold_out"] == [
        "oui",
        "oui",
        "oui",
        "",
    ]  # EF-14 : cuisine ou poste opérateur
    assert len(rows) == len(PERMISSIONS)


# --------------------------------------------------------------------- API
def test_api_me_lists_effective_permissions(login_as, operator):
    data = login_as(operator).get("/api/v1/accounts/me/").json()
    assert data["role"] == "OPERATEUR"
    assert "orders.create" in data["permissions"]
    assert "settings.manage" not in data["permissions"]


def test_api_users_is_reserved_to_verified_manager(login_as, operator, manager):
    assert login_as(operator).get("/api/v1/accounts/users/").status_code == 403
    assert login_as(manager, otp=False).get("/api/v1/accounts/users/").status_code == 403
    response = login_as(manager).get("/api/v1/accounts/users/")
    assert response.status_code == 200
    assert {u["username"] for u in response.json()["results"]} >= {"akissi", "awa"}


def test_api_requires_authentication(client):
    assert client.get("/api/v1/accounts/me/").status_code == 403
