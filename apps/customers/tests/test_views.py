"""Écrans et API clients : recherche HTMX, création rapide, fiche, droits (T-13, T-14)."""

import pytest
from django.urls import reverse

from apps.customers.models import Customer
from tests.factories import (
    CustomerFactory,
    CustomerPhoneFactory,
    NeighborhoodFactory,
    OrderFactory,
    OrderLineFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db
HTMX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def aya():
    customer = CustomerFactory(name="Aya Kouassi")
    CustomerPhoneFactory(customer=customer, number="0707123456")
    return customer


def test_lookup_suggests_then_shows_card_then_offers_creation(login_as, operator, aya):
    client = login_as(operator)
    suggestions = client.get(reverse("customers:lookup"), {"tel": "0707"}, **HTMX).content.decode()
    assert "Aya Kouassi" in suggestions

    OrderLineFactory(order=OrderFactory(customer=aya))
    card = client.get(
        reverse("customers:lookup"), {"tel": "07 07 12 34 56"}, **HTMX
    ).content.decode()
    assert "Dernière commande" in card
    assert "1 commande" in card

    unknown = client.get(
        reverse("customers:lookup"), {"tel": "0102030405"}, **HTMX
    ).content.decode()
    assert "Nouveau client" in unknown
    assert 'name="neighborhood"' in unknown


def test_quick_create_via_htmx_returns_customer_card(login_as, operator):
    NeighborhoodFactory(name="Riviera 3")
    response = login_as(operator).post(
        reverse("customers:quick_create"),
        {"phone": "0102030405", "name": "Fatou Diallo", "neighborhood": "Riviera 3"},
        **HTMX,
    )
    assert response.status_code == 200
    assert "Fatou Diallo" in response.content.decode()
    assert Customer.objects.get(name="Fatou Diallo").primary_phone == "0102030405"


def test_quick_create_unknown_neighborhood_asks_for_zone(login_as, operator):
    response = login_as(operator).post(
        reverse("customers:quick_create"),
        {"phone": "0102030405", "name": "Fatou", "neighborhood": "Inconnu"},
        **HTMX,
    )
    assert "choisissez la zone" in response.content.decode()
    assert not Customer.objects.exists()


def test_detail_and_consent_for_operator(login_as, operator, aya):
    client = login_as(operator)
    content = client.get(reverse("customers:detail", args=[aya.pk])).content.decode()
    assert "Consentement aux messages commerciaux" in content
    assert "Anonymiser" not in content  # réservé au gérant
    client.post(reverse("customers:consent", args=[aya.pk]), {"consent": "oui"})
    aya.refresh_from_db()
    assert aya.marketing_consent


def test_privacy_actions_are_reserved_to_manager(login_as, operator, manager, aya):
    assert (
        login_as(operator).get(reverse("customers:export_data", args=[aya.pk])).status_code == 403
    )
    client = login_as(manager)
    response = client.get(reverse("customers:export_data", args=[aya.pk]))
    assert response.json()["client"]["nom"] == "Aya Kouassi"
    client.post(reverse("customers:anonymize", args=[aya.pk]), {"confirm": "oui"})
    aya.refresh_from_db()
    assert not aya.is_anonymized  # confirmation exigée
    client.post(reverse("customers:anonymize", args=[aya.pk]), {"confirm": "ANONYMISER"})
    aya.refresh_from_db()
    assert aya.is_anonymized


@pytest.mark.parametrize(
    ("role", "expected"), [("GERANT", 200), ("OPERATEUR", 200), ("CUISINE", 403), ("LIVREUR", 403)]
)
def test_customer_screens_by_role(login_as, role, expected):
    client = login_as(UserFactory(username=f"u-{role}", role=role))
    assert client.get(reverse("customers:list")).status_code == expected
    assert client.get(reverse("customers:lookup")).status_code == expected


def test_list_filters(login_as, manager, aya):
    CustomerFactory(name="Sans consentement")
    aya.marketing_consent = True
    aya.save()
    content = (
        login_as(manager)
        .get(reverse("customers:list"), {"filtre": "sans-consentement"})
        .content.decode()
    )
    assert "Sans consentement" in content
    assert "Aya Kouassi" not in content


def test_api_lookup_create_and_reorder(login_as, operator, aya):
    client = login_as(operator)
    assert (
        client.get("/api/v1/customers/lookup/", {"phone": "0707123456"}).json()["name"]
        == "Aya Kouassi"
    )
    assert client.get("/api/v1/customers/lookup/", {"phone": "0102030405"}).status_code == 404

    NeighborhoodFactory(name="Plateau")
    created = client.post(
        "/api/v1/customers/",
        {"phone": "0102030405", "name": "Serge", "neighborhood": "Plateau"},
        content_type="application/json",
    )
    assert created.status_code == 201
    assert created.json()["addresses"][0]["neighborhood"] == "Plateau"
    duplicate = client.post(
        "/api/v1/customers/",
        {"phone": "0102030405", "name": "X", "neighborhood": "Plateau"},
        content_type="application/json",
    )
    assert duplicate.status_code == 400

    OrderLineFactory(order=OrderFactory(customer=aya), quantity=3)
    assert client.get(f"/api/v1/customers/{aya.pk}/reorder/").json()[0]["quantity"] == 3
