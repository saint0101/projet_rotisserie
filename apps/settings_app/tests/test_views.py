"""Écran Paramètres : modification sans développeur, tracée dans l'audit (EF-56, T-05, T-06)."""

import datetime as dt

import pytest
from django.urls import reverse

from apps.audit.models import AuditAction, AuditLog
from apps.customers.models import Address
from apps.settings_app.models import (
    BusinessSettings,
    DeliveryZone,
    MessageTemplate,
    Neighborhood,
    OpeningHours,
)
from tests.factories import CustomerFactory, ZoneFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup_data():
    BusinessSettings.load()
    zone = ZoneFactory(code="cocody", name="Cocody", fee=1000, travel_minutes=15)
    Neighborhood.objects.create(name="Danga", zone=zone)
    for day in range(7):
        OpeningHours.objects.create(
            weekday=day, is_open=True, opens_at=dt.time(11), closes_at=dt.time(22)
        )
    MessageTemplate.objects.create(
        code="recu", title="Envoi du justificatif", body="Bonjour {client}"
    )
    return zone


def form_data(client):
    """Reprend toutes les valeurs affichées (comme un navigateur), à modifier ensuite."""
    response = client.get(reverse("settings_app:edit"))
    data = {}
    for name in ("general", "zones", "hours", "message_templates"):
        obj = response.context[name]
        forms = obj.forms if hasattr(obj, "forms") else [obj]
        if hasattr(obj, "management_form"):
            for field in obj.management_form:
                data[field.html_name] = field.value()
        for form in forms:
            for field in form:
                value = field.value()
                if isinstance(value, bool):
                    if value:
                        data[field.html_name] = "on"
                elif value is not None:
                    data[field.html_name] = (
                        value.strftime("%H:%M") if isinstance(value, dt.time) else value
                    )
    return data


def test_page_renders_all_sections(login_as, manager, setup_data):
    content = login_as(manager).get(reverse("settings_app:edit")).content.decode()
    for title in (
        "Zones et frais de livraison",
        "Seuils et plafonds",
        "Horaires d'ouverture",
        "Messages types",
        "Justificatif",
    ):
        assert title in content


def test_change_fee_and_threshold_is_saved_and_audited(login_as, manager, setup_data):
    client = login_as(manager)
    data = form_data(client)
    data["z-0-fee"] = 1500
    data["g-free_delivery_threshold"] = 20000
    response = client.post(reverse("settings_app:edit"), data)
    assert response.status_code == 302

    setup_data.refresh_from_db()
    assert setup_data.fee == 1500
    assert BusinessSettings.load().free_delivery_threshold == 20000
    entries = AuditLog.objects.filter(action=AuditAction.SETTINGS_CHANGE)
    zone_entry = entries.get(target_type="settings_app.DeliveryZone")
    assert (zone_entry.before, zone_entry.after) == ({"fee": 1000}, {"fee": 1500})
    assert entries.get(target_type="settings_app.BusinessSettings").after == {
        "free_delivery_threshold": 20000
    }


def test_unchanged_form_writes_nothing_to_audit(login_as, manager, setup_data):
    client = login_as(manager)
    client.post(reverse("settings_app:edit"), form_data(client))
    assert not AuditLog.objects.exists()


def test_new_zone_with_neighborhoods(login_as, manager, setup_data):
    client = login_as(manager)
    data = form_data(client)
    data.update(
        {
            "z-1-name": "Bingerville",
            "z-1-fee": 2500,
            "z-1-travel_minutes": 40,
            "z-1-neighborhoods": "Bingerville centre\nSantai",
            "z-1-is_active": "on",
        }
    )
    client.post(reverse("settings_app:edit"), data)
    zone = DeliveryZone.objects.get(name="Bingerville")
    assert zone.code == "bingerville"
    assert set(zone.neighborhoods.values_list("name", flat=True)) == {
        "Bingerville centre",
        "Santai",
    }


def test_neighborhood_used_by_an_address_is_kept(login_as, manager, setup_data):
    danga = Neighborhood.objects.get(name="Danga")
    Address.objects.create(customer=CustomerFactory(), neighborhood=danga)
    client = login_as(manager)
    data = form_data(client)
    data["z-0-neighborhoods"] = "Riviera Golf"
    response = client.post(reverse("settings_app:edit"), data, follow=True)
    assert Neighborhood.objects.filter(name="Danga").exists()
    assert "conservé" in response.content.decode()


def test_invalid_hours_are_refused(login_as, manager, setup_data):
    client = login_as(manager)
    data = form_data(client)
    data["h-0-opens_at"], data["h-0-closes_at"] = "23:00", "10:00"
    response = client.post(reverse("settings_app:edit"), data)
    assert response.status_code == 200
    assert OpeningHours.objects.get(weekday=0).opens_at == dt.time(11)


def test_session_timeouts_have_safe_bounds(login_as, manager, setup_data):
    client = login_as(manager)
    data = form_data(client)
    data["g-session_idle_minutes_manager"] = 1000
    assert client.post(reverse("settings_app:edit"), data).status_code == 200
    assert BusinessSettings.load().session_idle_minutes_manager == 30
