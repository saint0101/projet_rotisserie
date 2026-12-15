"""Écran Journal d'audit (T-06)."""

import pytest
from django.urls import reverse

from apps.audit.models import AuditAction
from apps.audit.services import changes, record, snapshot
from tests.factories import ZoneFactory

pytestmark = pytest.mark.django_db


def test_list_filters_and_csv_export(login_as, manager, operator):
    zone = ZoneFactory(name="Cocody")
    record(manager, AuditAction.SETTINGS_CHANGE, zone, before={"fee": 1000}, after={"fee": 1500})
    record(operator, AuditAction.CANCELLATION, target_label="#042", reason="Client a annulé")
    client = login_as(manager)

    content = client.get(reverse("audit:list")).content.decode()
    assert "Cocody" in content
    assert "#042" in content
    assert "fee : 1500" in content

    filtered = client.get(
        reverse("audit:list"), {"action": AuditAction.CANCELLATION}
    ).content.decode()
    assert "#042" in filtered
    assert "Cocody" not in filtered
    by_actor = client.get(reverse("audit:list"), {"auteur": manager.pk}).content.decode()
    assert "Cocody" in by_actor
    assert "#042" not in by_actor

    csv = client.get(reverse("audit:list"), {"q": "Cocody", "format": "csv"})
    body = csv.content.decode("utf-8-sig")
    assert csv["Content-Type"].startswith("text/csv")
    assert body.splitlines()[0].startswith("Date,Auteur,Action")
    assert "Cocody" in body
    assert "#042" not in body


def test_record_captures_ip_and_changes_helper(rf, manager, settings):
    settings.TRUSTED_PROXY_COUNT = 2  # Cloudflare → Nginx (prod)
    request = rf.get("/", HTTP_X_FORWARDED_FOR="41.207.1.2, 10.0.0.1")
    entry = record(manager, AuditAction.EXPORT, target_label="Commandes", request=request)
    assert entry.ip_address == "41.207.1.2"
    zone = ZoneFactory(fee=1000)
    before = snapshot(zone, ["name", "fee"])
    zone.fee = 2000
    assert changes(before, snapshot(zone, ["name", "fee"])) == ({"fee": 1000}, {"fee": 2000})


def test_audit_csv_neutralizes_formulas(login_as, manager):
    record(manager, AuditAction.EXPORT, target_label="=1+1", reason="@SUM(A1)")
    response = login_as(manager).get(reverse("audit:list"), {"format": "csv"})
    body = response.content.decode("utf-8-sig")
    assert "'=1+1" in body
    assert "'@SUM(A1)" in body
