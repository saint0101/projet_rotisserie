"""manage.py seed_demo : données de la maquette, cohérentes et rechargeables."""

import pytest
from django.core.management import CommandError, call_command
from django.db.models import F

from apps.accounts.models import User
from apps.catalog.models import Product
from apps.orders.models import DailyCounter, Order, OrderStatus
from apps.receipts.models import Receipt, ReceiptCounter
from apps.settings_app.models import Channel

pytestmark = pytest.mark.django_db


def test_seed_demo_loads_reference_data_and_consistent_orders():
    call_command("seed_demo", verbosity=0)

    assert set(Channel.objects.values_list("code", flat=True)) == {
        "TELEPHONE",
        "WHATSAPP",
        "YANGO_FOOD",
        "GLOVO",
        "COMPTOIR",
    }
    assert Product.objects.count() == 21
    assert User.objects.count() == 6
    assert all(u.has_pin for u in User.objects.all())
    assert Order.objects.count() == 18
    # Montants cohérents (également garantis par les contraintes en base)
    assert not Order.objects.exclude(
        total=F("items_total") + F("delivery_fee") - F("discount_amount")
    ).exists()
    # Glovo au prix Glovo (RG-04) : Menu Duo 7 000 sur Glovo contre 6 000 en direct
    glovo = Order.objects.get(daily_number=33)
    assert glovo.lines.get().unit_price == 7000
    # Chaque commande a un historique qui commence par BROUILLON et finit sur son statut
    for order in Order.objects.prefetch_related("events"):
        events = [e.to_status for e in order.events.all()]
        assert events[0] == OrderStatus.BROUILLON
        assert events[-1] == order.status
    # Numéros : compteurs alignés, justificatifs sans trou à partir de 1
    assert DailyCounter.objects.get().last_number == 48
    numbers = sorted(Receipt.objects.values_list("number", flat=True))
    assert numbers == list(range(1, len(numbers) + 1))
    assert ReceiptCounter.objects.get().last_number == len(numbers)


def test_seed_demo_is_idempotent():
    call_command("seed_demo", verbosity=0)
    call_command("seed_demo", verbosity=0)
    assert Order.objects.count() == 18
    assert Product.objects.count() == 21


def test_seed_demo_is_refused_in_production(settings):
    settings.ENV_NAME = "prod"
    with pytest.raises(CommandError):
        call_command("seed_demo", verbosity=0)
