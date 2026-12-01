"""Clients : recherche, création rapide, même commande, consentement, droits (T-13 à T-15)."""

import pytest
from django.utils import timezone

from apps.audit.models import AuditAction, AuditLog
from apps.customers import services
from apps.customers.models import Customer, CustomerPhone
from apps.orders.models import Order
from tests.factories import (
    CustomerFactory,
    CustomerPhoneFactory,
    NeighborhoodFactory,
    OptionFactory,
    OrderFactory,
    OrderLineFactory,
    ProductFactory,
    ZoneFactory,
)

pytestmark = pytest.mark.django_db


def customer_with_phone(number="0707123456", name="Aya Kouassi"):
    customer = CustomerFactory(name=name)
    CustomerPhoneFactory(customer=customer, number=number)
    return customer


def test_find_by_ten_digits_in_few_queries(django_assert_max_num_queries):
    customer = customer_with_phone()
    with django_assert_max_num_queries(3):  # client + téléphones + adresses
        found = services.find_by_phone("07 07 12 34 56")
        assert found == customer
        list(found.phones.all())
        list(found.addresses.all())
    assert services.find_by_phone("+225 0707123456") == customer
    assert services.find_by_phone("070712345") is None


def test_suggestions_start_at_four_digits():
    customer_with_phone("0707123456", "Aya")
    customer_with_phone("0707999999", "Koffi")
    customer_with_phone("0545678912", "Mariam")
    assert services.suggest_by_phone("070") == []
    assert {c.name for c in services.suggest_by_phone("0707")} == {"Aya", "Koffi"}
    assert [c.name for c in services.suggest_by_phone("07071")] == ["Aya"]


def test_quick_create_with_known_neighborhood_takes_its_zone(operator):
    cocody = ZoneFactory(name="Cocody", fee=1000)
    NeighborhoodFactory(name="Riviera 3", zone=cocody)
    customer = services.quick_create(
        operator, phone="05 45 67 89 12", name="Koffi Yao", neighborhood="riviera 3"
    )
    address = customer.addresses.get()
    assert customer.primary_phone == "0545678912"
    assert (address.neighborhood.name, address.zone) == ("Riviera 3", cocody)
    assert AuditLog.objects.filter(
        action=AuditAction.CUSTOMER_CHANGE, reason="Création rapide"
    ).exists()


def test_quick_create_with_unknown_neighborhood_requires_zone(operator):
    with pytest.raises(services.CustomerError, match="zone"):
        services.quick_create(
            operator, phone="0545678912", name="Koffi", neighborhood="Bingerville"
        )
    zone = ZoneFactory()
    customer = services.quick_create(
        operator, phone="0545678912", name="Koffi", neighborhood="Bingerville", zone=zone
    )
    address = customer.addresses.get()
    assert (address.neighborhood, address.details, address.zone) == (None, "Bingerville", zone)


def test_quick_create_refuses_known_number(operator):
    customer_with_phone("0707123456")
    with pytest.raises(services.CustomerError, match="déjà"):
        services.quick_create(
            operator, phone="0707123456", name="Autre", neighborhood="X", zone=ZoneFactory()
        )


def test_reorder_copies_last_order_lines_with_options(operator):
    customer = customer_with_phone()
    old = OrderFactory(customer=customer, validated_at=timezone.now() - timezone.timedelta(days=3))
    OrderLineFactory(order=old, product=ProductFactory(name="Ancien"))
    last = OrderFactory(customer=customer)
    poulet = ProductFactory(name="Poulet entier")
    attieke = OptionFactory(name="Attiéké")
    line = OrderLineFactory(order=last, product=poulet, quantity=2, note="bien grillé")
    line.options.create(
        option=attieke, group_name="Accompagnement", option_name="Attiéké", price_delta=500
    )
    OrderLineFactory(order=last, product=ProductFactory(name="Bissap", is_available=False))
    OrderLineFactory(order=last, product=ProductFactory(name="Retiré", is_active=False))
    OrderFactory(
        customer=customer,
        status="ANNULEE",
        validated_at=timezone.now() + timezone.timedelta(minutes=5),
    )

    lines = services.reorder_lines(customer)
    assert [(rl.product_name, rl.quantity) for rl in lines] == [("Poulet entier", 2), ("Bissap", 1)]
    assert lines[0].option_ids == [attieke.pk]
    assert lines[0].note == "bien grillé"
    assert lines[1].is_available is False
    assert lines[1].unavailable_reason == "Produit épuisé"


def test_reorder_flags_sold_out_option():
    customer = customer_with_phone()
    line = OrderLineFactory(order=OrderFactory(customer=customer))
    option = OptionFactory(name="Alloco", is_available=False)
    line.options.create(
        option=option, group_name="Accompagnement", option_name="Alloco", price_delta=1000
    )
    assert services.reorder_lines(customer)[0].unavailable_reason == "Option épuisée : Alloco"


def test_consent_is_dated_and_audited(operator):
    customer = CustomerFactory()
    services.set_consent(operator, customer, True)
    assert customer.marketing_consent
    assert customer.marketing_consent_at is not None
    entry = AuditLog.objects.get(reason="Consentement")
    assert entry.after["consentement"] is True
    services.set_consent(operator, customer, True)  # inchangé : pas de nouvelle trace
    assert AuditLog.objects.filter(reason="Consentement").count() == 1


def test_phone_rules(operator):
    customer = customer_with_phone("0707123456")
    other = customer_with_phone("0545678912", "Koffi")
    with pytest.raises(services.CustomerError, match="Koffi"):
        services.add_phone(operator, customer, "0545678912")
    services.add_phone(operator, customer, "0102030405")
    with pytest.raises(services.CustomerError, match="au moins un"):
        services.remove_phone(operator, other.phones.get())
    services.remove_phone(operator, customer.phones.get(number="0707123456"))
    assert customer.phones.get().is_primary


def test_anonymize_removes_personal_data_but_keeps_orders(manager):
    customer = customer_with_phone()
    NeighborhoodFactory()
    order = OrderFactory(
        customer=customer,
        customer_name="Aya Kouassi",
        customer_phone="0707123456",
        delivery_landmark="Portail vert",
    )
    data = services.export_personal_data(customer)
    assert data["telephones"] == ["0707123456"]
    assert data["commandes"][0]["total"] == order.total

    services.anonymize(manager, customer)
    customer.refresh_from_db()
    order.refresh_from_db()
    assert customer.is_anonymized
    assert customer.name == services.ANONYMIZED_NAME
    assert not CustomerPhone.objects.filter(customer=customer).exists()
    assert (order.customer_name, order.customer_phone, order.delivery_landmark) == (
        services.ANONYMIZED_NAME,
        "",
        "",
    )
    assert Order.objects.filter(pk=order.pk).exists()
    assert services.find_by_phone("0707123456") is None
    assert Customer.objects.count() == 1
