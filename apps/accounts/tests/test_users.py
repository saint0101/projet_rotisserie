"""Gestion des utilisateurs par le gérant (T-04), tracée dans l'audit (T-06)."""

import pytest
from django.urls import reverse

from apps.accounts.models import Role, User
from apps.audit.models import AuditAction, AuditLog

pytestmark = pytest.mark.django_db


def test_create_team_member_shows_temporary_pin_once(login_as, manager):
    client = login_as(manager)
    response = client.post(
        reverse("accounts:user_create"),
        {
            "first_name": "Moussa",
            "last_name": "Coulibaly",
            "role": Role.CUISINE,
            "phone": "0701020304",
            "color": "#842719",
        },
    )
    assert response.status_code == 200
    user = User.objects.get(first_name="Moussa")
    assert user.username == "moussa"
    assert user.must_change_pin
    assert not user.has_usable_password()
    pin = response.context["secret"]
    assert len(pin) == 4
    assert user.check_pin(pin)
    entry = AuditLog.objects.get(action=AuditAction.USER_CHANGE, target_id=str(user.pk))
    assert entry.actor == manager
    assert entry.after["role"] == "CUISINE"
    assert pin not in str(entry.after)  # le secret n'est jamais journalisé


def test_create_manager_gets_temporary_password(login_as, manager):
    response = login_as(manager).post(
        reverse("accounts:user_create"),
        {"first_name": "Paul", "role": Role.GERANT, "color": "#842719"},
    )
    user = User.objects.get(first_name="Paul")
    assert user.check_password(response.context["secret"])
    assert not user.has_pin


def test_edit_user_records_before_and_after(login_as, manager, operator):
    login_as(manager).post(
        reverse("accounts:user_edit", args=[operator.pk]),
        {
            "first_name": operator.first_name,
            "last_name": operator.last_name,
            "role": Role.CUISINE,
            "phone": "",
            "color": "#842719",
        },
    )
    operator.refresh_from_db()
    assert operator.role == Role.CUISINE
    entry = AuditLog.objects.filter(reason="Modification").get()
    assert (entry.before, entry.after) == ({"role": "OPERATEUR"}, {"role": "CUISINE"})


def test_invalid_phone_is_rejected(login_as, manager):
    response = login_as(manager).post(
        reverse("accounts:user_create"),
        {"first_name": "X", "role": Role.LIVREUR, "phone": "12", "color": "#842719"},
    )
    assert response.status_code == 200
    assert "10 chiffres" in response.content.decode()
    assert not User.objects.filter(first_name="X").exists()


def test_deactivate_and_reactivate(login_as, manager, operator):
    client = login_as(manager)
    client.post(reverse("accounts:user_toggle_active", args=[operator.pk]))
    operator.refresh_from_db()
    assert not operator.is_active
    client.post(reverse("accounts:user_toggle_active", args=[operator.pk]))
    operator.refresh_from_db()
    assert operator.is_active


def test_manager_cannot_deactivate_own_account(login_as, manager):
    login_as(manager).post(reverse("accounts:user_toggle_active", args=[manager.pk]))
    manager.refresh_from_db()
    assert manager.is_active


def test_list_shows_locked_accounts_and_matrix(login_as, manager, operator, client, terminal):
    for _ in range(5):
        client.post(reverse("accounts:pin_login", args=[operator.username]), {"pin": "0000"})
    content = login_as(manager).get(reverse("accounts:user_list")).content.decode()
    assert "Verrouillé" in content
    assert "Matrice des droits" in content


def test_actions_require_post(login_as, manager, operator):
    client = login_as(manager)
    for name in ("user_reset_pin", "user_unlock", "user_toggle_active"):
        assert client.get(reverse(f"accounts:{name}", args=[operator.pk])).status_code == 405
