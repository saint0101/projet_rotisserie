"""Clients : numéro unique sur 10 chiffres, zone déduite du quartier (EF-03, EF-12, RG-02)."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.customers.models import Address, Customer, CustomerPhone
from tests.factories import CustomerFactory, CustomerPhoneFactory, NeighborhoodFactory

pytestmark = pytest.mark.django_db


def test_a_phone_number_belongs_to_one_customer_only():
    CustomerPhoneFactory(number="0707123456")
    with pytest.raises(IntegrityError), transaction.atomic():
        CustomerPhoneFactory(number="0707123456")


@pytest.mark.parametrize("number", ["070712345", "07071234567", "07-07-12-34", "abcdefghij"])
def test_phone_must_have_exactly_ten_digits(number):
    phone = CustomerPhone(customer=CustomerFactory(), number=number)
    with pytest.raises(ValidationError):
        phone.full_clean()


def test_search_by_phone_uses_one_query(django_assert_num_queries):
    CustomerPhoneFactory(number="0545678912", customer=CustomerFactory(name="Koffi Yao"))
    with django_assert_num_queries(1):
        assert [c.name for c in Customer.objects.by_phone("0545678912")] == ["Koffi Yao"]


def test_address_zone_comes_from_neighborhood():
    neighborhood = NeighborhoodFactory(name="Riviera 3")
    address = Address.objects.create(
        customer=CustomerFactory(), neighborhood=neighborhood, landmark="Portail vert"
    )
    assert address.zone == neighborhood.zone
    assert str(address) == "Riviera 3 · Portail vert"


def test_primary_phone():
    customer = CustomerFactory()
    CustomerPhoneFactory(customer=customer, number="0102345678", is_primary=False)
    CustomerPhoneFactory(customer=customer, number="0749001122", is_primary=True)
    assert customer.primary_phone == "0749001122"
