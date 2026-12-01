"""Connexion : PIN des postes, verrouillage après 5 échecs, gérant + 2FA, session (T-04, T-08)."""

import datetime as dt
import time

import pytest
from django.urls import reverse
from django.utils import timezone
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts import services
from apps.accounts.middleware import LAST_ACTIVITY_KEY
from apps.audit.models import AuditAction, AuditLog
from apps.settings_app.models import BusinessSettings

pytestmark = pytest.mark.django_db


def pin_url(user):
    return reverse("accounts:pin_login", args=[user.username])


def token_for(device):
    return f"{totp(device.bin_key, step=device.step, t0=device.t0, digits=device.digits):06d}"


# ------------------------------------------------------------------ PIN
def test_login_picker_lists_team_but_not_manager(client, operator, manager):
    content = client.get(reverse("accounts:login")).content.decode()
    assert operator.get_full_name() in content
    assert reverse("accounts:pin_login", args=[manager.username]) not in content


def test_correct_pin_logs_in_and_redirects_to_role_space(client, operator):
    response = client.post(pin_url(operator), {"pin": "2580"})
    assert response.status_code == 302
    assert response["Location"] == reverse("orders:home")
    assert client.get(reverse("orders:home")).status_code == 200


def test_wrong_pin_shows_remaining_attempts(client, operator):
    response = client.post(pin_url(operator), {"pin": "0000"})
    assert response.status_code == 200
    assert "Encore 4 essais" in response.content.decode()


def test_five_failures_lock_the_account_even_with_the_right_pin(client, operator):
    for _ in range(5):
        client.post(pin_url(operator), {"pin": "0000"})
    assert services.is_locked(operator.username)

    response = client.post(pin_url(operator), {"pin": "2580"})
    assert response.status_code == 403
    assert "Compte verrouillé" in response.content.decode()
    assert "_auth_user_id" not in client.session
    assert AuditLog.objects.filter(
        action=AuditAction.LOGIN_LOCKOUT, target_id=str(operator.pk)
    ).exists()


def test_manager_unlock_restores_access(client, operator, manager):
    for _ in range(5):
        client.post(pin_url(operator), {"pin": "0000"})
    services.unlock(manager, operator)
    assert not services.is_locked(operator.username)
    assert client.post(pin_url(operator), {"pin": "2580"})["Location"] == reverse("orders:home")


def test_success_resets_failure_counter(client, operator):
    for _ in range(4):
        client.post(pin_url(operator), {"pin": "0000"})
    client.post(pin_url(operator), {"pin": "2580"})
    client.post(reverse("accounts:logout"))
    response = client.post(pin_url(operator), {"pin": "0000"})
    assert "Encore 4 essais" in response.content.decode()


def test_manager_cannot_log_in_with_a_pin(client, manager, rf):
    response = client.get(pin_url(manager))
    assert response["Location"] == reverse("accounts:manager_login")
    from django.contrib.auth import authenticate

    assert authenticate(rf.post("/"), username=manager.username, pin="7391") is None


def test_temporary_pin_must_be_changed_then_works(client, operator, manager):
    pin = services.reset_pin(manager, operator)
    response = client.post(pin_url(operator), {"pin": pin})
    assert response["Location"] == reverse("accounts:change_pin")

    response = client.post(reverse("accounts:change_pin"), {"pin": "1234", "pin_confirm": "1234"})
    assert "trop facile" in response.content.decode()
    response = client.post(reverse("accounts:change_pin"), {"pin": "8642", "pin_confirm": "8642"})
    assert response["Location"] == reverse("orders:home")
    operator.refresh_from_db()
    assert not operator.must_change_pin
    assert operator.check_pin("8642")


def test_temporary_pin_expires_after_24_hours(client, operator, manager):
    pin = services.reset_pin(manager, operator)
    type(operator).objects.filter(pk=operator.pk).update(
        pin_set_at=timezone.now() - dt.timedelta(hours=25)
    )
    response = client.post(pin_url(operator), {"pin": pin})
    assert response.status_code == 200
    assert "expiré" in response.content.decode()


def test_logout_requires_post(client, operator):
    client.post(pin_url(operator), {"pin": "2580"})
    assert client.get(reverse("accounts:logout")).status_code == 405
    assert client.post(reverse("accounts:logout"))["Location"] == reverse("accounts:login")


# ------------------------------------------------------------- gérant + 2FA
def test_manager_password_then_totp(client, manager, manager_device):
    response = client.post(
        reverse("accounts:manager_login"),
        {"username": "akissi", "password": "Mot-de-passe-solide-2026"},
    )
    assert response["Location"] == reverse("accounts:otp_verify")
    # Avant la 2FA, l'espace gérant reste fermé.
    assert client.get(reverse("dashboard:home"))["Location"] == reverse("accounts:otp_verify")

    response = client.post(reverse("accounts:otp_verify"), {"token": token_for(manager_device)})
    assert response["Location"] == reverse("dashboard:home")
    assert client.get(reverse("dashboard:home")).status_code == 200


def test_manager_first_login_enrolls_totp(client, manager):
    client.post(
        reverse("accounts:manager_login"),
        {"username": "akissi", "password": "Mot-de-passe-solide-2026"},
    )
    response = client.get(reverse("accounts:otp_setup"))
    assert b"data:image/svg+xml;base64," in response.content
    device = TOTPDevice.objects.get(user=manager, confirmed=False)

    response = client.post(reverse("accounts:otp_setup"), {"token": token_for(device)})
    assert response["Location"] == reverse("dashboard:home")
    device.refresh_from_db()
    assert device.confirmed


def test_wrong_password_is_counted_and_locks_after_five(client, manager):
    for _ in range(5):
        client.post(reverse("accounts:manager_login"), {"username": "akissi", "password": "faux"})
    assert services.is_locked("akissi")
    response = client.post(
        reverse("accounts:manager_login"),
        {"username": "akissi", "password": "Mot-de-passe-solide-2026"},
    )
    assert response.status_code == 403


def test_team_member_cannot_use_manager_login(client, operator):
    operator.set_password("Mot-de-passe-solide-2026")
    operator.save()
    response = client.post(
        reverse("accounts:manager_login"),
        {"username": "awa", "password": "Mot-de-passe-solide-2026"},
    )
    assert "_auth_user_id" not in client.session
    assert "avec son code" in response.content.decode()


def test_five_wrong_totp_codes_log_the_manager_out(client, manager, manager_device):
    client.post(
        reverse("accounts:manager_login"),
        {"username": "akissi", "password": "Mot-de-passe-solide-2026"},
    )
    for _ in range(5):
        response = client.post(reverse("accounts:otp_verify"), {"token": "000000"})
    assert response["Location"] == reverse("accounts:manager_login")
    assert "_auth_user_id" not in client.session


# ------------------------------------------------------------------ session
def test_session_expires_after_inactivity(login_as, operator):
    settings_ = BusinessSettings.load()
    settings_.session_idle_minutes_staff = 30
    settings_.save()
    client = login_as(operator)
    assert client.get(reverse("orders:home")).status_code == 200

    session = client.session
    session[LAST_ACTIVITY_KEY] = time.time() - 31 * 60
    session.save()
    response = client.get(reverse("orders:home"))
    assert response["Location"] == reverse("accounts:login")
    assert "_auth_user_id" not in client.session


def test_manager_session_is_shorter(login_as, manager):
    client = login_as(manager)
    session = client.session
    session[LAST_ACTIVITY_KEY] = time.time() - 31 * 60  # défaut gérant : 30 min
    session.save()
    assert client.get(reverse("dashboard:home"))["Location"] == reverse("accounts:login")


# ------------------------------------------------------------------- poste
def test_workstation_cookie_is_recorded_in_audit(client, operator, manager, login_as):
    from apps.accounts.models import Workstation

    caisse = Workstation.objects.create(name="Caisse 1", kind="CAISSE")
    client.post(reverse("accounts:workstation"), {"workstation": caisse.pk})
    client = login_as(manager)
    client.post(reverse("accounts:user_reset_pin", args=[operator.pk]))
    assert AuditLog.objects.filter(reason="PIN réinitialisé").get().workstation == "Caisse 1"
