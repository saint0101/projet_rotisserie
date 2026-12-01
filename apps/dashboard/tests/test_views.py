"""Pilotage : en direct, journée, rapprochement (T-48, T-49)."""

import datetime as dt

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.dashboard import services
from apps.dashboard.models import ChannelStatement
from tests.factories import OrderFactory

pytestmark = pytest.mark.django_db


def test_live_dashboard_for_the_manager(login_as, manager, ready_order):
    ready_order()
    client = login_as(manager)
    content = client.get(reverse("dashboard:home")).content.decode()
    assert "CA du jour" in content
    assert "Commandes par statut" in content
    assert "Yacouba Sylla" in content
    assert 'data-live="operateur"' in content
    assert client.get(reverse("dashboard:live")).status_code == 200


def test_journee_screen_shows_all_kpis(login_as, manager, ready_order):
    ready_order()
    content = login_as(manager).get(reverse("dashboard:journee")).content.decode()
    for code in [f"KPI-{n:02d}" for n in range(1, 16) if n not in (5,)]:
        assert code in content
    assert "Heures de pointe" in content
    assert "hier à la même heure" in content
    past = login_as(manager).get(reverse("dashboard:journee") + "?jour=2026-11-20")
    assert "comparée à la veille" in past.content.decode()


def test_dashboard_is_for_the_manager_only(login_as, operator, manager):
    assert login_as(operator).get(reverse("dashboard:journee")).status_code == 403
    assert login_as(manager, otp=False).get(reverse("dashboard:home")).status_code == 302


def test_reconciliation_shows_missing_orders(login_as, manager, shop):
    monday = services.week_start(timezone.localdate()) - dt.timedelta(days=7)
    when = timezone.make_aware(dt.datetime.combine(monday + dt.timedelta(days=2), dt.time(12)))
    for _ in range(3):
        OrderFactory(channel=shop.glovo, opened_at=when, items_total=5000, delivery_fee=0)
    OrderFactory(channel=shop.glovo, opened_at=when, status="ANNULEE", cancelled_at=when)
    client = login_as(manager)
    url = reverse("dashboard:rapprochement") + f"?semaine={monday.isoformat()}"
    assert "À saisir" in client.get(url).content.decode()
    client.post(
        url,
        {f"orders_{shop.glovo.pk}": "4", f"amount_{shop.glovo.pk}": "20 000"},
    )
    statement = ChannelStatement.objects.get(channel=shop.glovo)
    assert (statement.period_start, statement.declared_orders) == (monday, 4)
    r = services.reconciliation(monday)
    glovo = next(row for row in r.rows if row.channel == shop.glovo)
    assert (glovo.tool_orders, glovo.missing, glovo.amount_gap) == (3, 1, 5000)
    assert r.coverage == 0.75
    assert "75 %" in client.get(url).content.decode()
