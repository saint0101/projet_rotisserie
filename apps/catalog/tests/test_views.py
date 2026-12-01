"""Écrans et API du catalogue, droits par rôle (T-09, T-10, EF-13, EF-14)."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.catalog.models import Option, Product
from apps.catalog.services import menu_for_channel
from apps.settings_app.models import PriceList
from tests.factories import (
    CategoryFactory,
    ChannelFactory,
    OptionFactory,
    OptionGroupFactory,
    OrderLineFactory,
    ProductFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


def product_data(category, **extra):
    data = {
        "name": "Demi-poulet braisé",
        "short_name": "Demi-poulet",
        "category": category.pk,
        "description": "",
        "price_direct": 3500,
        "price_yango": 4000,
        "price_glovo": 4000,
        "is_available": "on",
        "is_active": "on",
        "needs_preparation": "on",
        "sort_order": 0,
    }
    data.update(extra)
    return data


def test_new_product_appears_in_entry_grid_without_restart(login_as, manager):
    category = CategoryFactory()
    buffer = io.BytesIO()
    Image.new("RGB", (300, 300)).save(buffer, format="JPEG")
    photo = SimpleUploadedFile("p.jpg", buffer.getvalue(), content_type="image/jpeg")
    response = login_as(manager).post(
        reverse("catalog:product_create"), {**product_data(category), "new_photo": photo}
    )
    assert response.status_code == 302
    channel = ChannelFactory()
    item = next(i for i in menu_for_channel(channel) if i.name == "Demi-poulet braisé")
    assert item.price == 3500
    assert item.photo_url.endswith(".webp")


def test_platform_price_below_direct_is_refused(login_as, manager):
    response = login_as(manager).post(
        reverse("catalog:product_create"), product_data(CategoryFactory(), price_glovo=3000)
    )
    assert response.status_code == 200
    assert "inférieur au prix direct" in response.content.decode()
    assert not Product.objects.exists()


def test_list_shows_prices_per_channel(login_as, manager):
    ProductFactory(name="Brochettes", prices={PriceList.DIRECT: 2500, PriceList.GLOVO: 3000})
    content = login_as(manager).get(reverse("catalog:list")).content.decode()
    assert "Brochettes" in content
    assert "3 000" in content


@pytest.mark.parametrize(
    ("role", "expected"), [("GERANT", 200), ("OPERATEUR", 200), ("CUISINE", 200), ("LIVREUR", 403)]
)
def test_sold_out_board_access(login_as, role, expected):
    ProductFactory()
    assert (
        login_as(UserFactory(username=f"u-{role}", role=role))
        .get(reverse("catalog:sold_out"))
        .status_code
        == expected
    )


def test_kitchen_toggles_sold_out_with_htmx(login_as):
    product = ProductFactory(name="Ailes")
    client = login_as(UserFactory(username="moussa", role="CUISINE"))
    response = client.post(
        reverse("catalog:toggle_availability", args=[product.pk]),
        {"tile": "1"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert "ÉPUISÉ" in response.content.decode()
    product.refresh_from_db()
    assert not product.is_available


def test_kitchen_board_uses_dark_theme(login_as):
    ProductFactory()
    content = (
        login_as(UserFactory(username="moussa", role="CUISINE"))
        .get(reverse("catalog:sold_out"))
        .content.decode()
    )
    assert 'data-bs-theme="dark"' in content


@pytest.mark.parametrize(
    "url_name",
    ["catalog:list", "catalog:product_create", "catalog:option_groups", "catalog:categories"],
)
def test_management_screens_are_reserved_to_manager(login_as, operator, url_name):
    assert login_as(operator).get(reverse(url_name)).status_code == 403


def test_option_already_sold_is_withdrawn_instead_of_deleted(login_as, manager):
    group = OptionGroupFactory(name="Sauce")
    used = OptionFactory(group=group, name="Piment")
    unused = OptionFactory(group=group, name="Mayonnaise")
    line = OrderLineFactory()
    line.options.create(option=used, group_name="Sauce", option_name="Piment", price_delta=0)

    data = {
        "name": "Sauce",
        "is_required": "on",
        "max_choices": 1,
        "sort_order": 0,
        "o-TOTAL_FORMS": 4,
        "o-INITIAL_FORMS": 2,
        "o-MIN_NUM_FORMS": 0,
        "o-MAX_NUM_FORMS": 1000,
    }
    for i, option in enumerate((used, unused)):
        data.update(
            {
                f"o-{i}-id": option.pk,
                f"o-{i}-name": option.name,
                f"o-{i}-price_delta": 0,
                f"o-{i}-is_available": "on",
                f"o-{i}-sort_order": 0,
                f"o-{i}-DELETE": "on",
            }
        )
    data.update(
        {
            "o-2-name": "Moutarde",
            "o-2-price_delta": 100,
            "o-2-is_available": "on",
            "o-2-sort_order": 2,
        }
    )
    data.update(
        {"o-3-name": "", "o-3-price_delta": 0, "o-3-is_available": "on", "o-3-sort_order": 0}
    )  # ligne vide
    response = login_as(manager).post(
        reverse("catalog:option_group_edit", args=[group.pk]), data, follow=True
    )
    assert "retirée de la vente" in response.content.decode()
    assert Option.objects.get(pk=used.pk).is_available is False
    assert not Option.objects.filter(pk=unused.pk).exists()
    assert Option.objects.filter(group=group, name="Moutarde", price_delta=100).exists()


def test_api_menu_and_availability(login_as, operator):
    ChannelFactory(code="GLOVO", label="Glovo", price_list=PriceList.GLOVO)
    product = ProductFactory(name="Poulet", prices={PriceList.DIRECT: 6500, PriceList.GLOVO: 7500})
    client = login_as(operator)
    menu = client.get("/api/v1/catalog/menu/", {"channel": "GLOVO"}).json()
    assert menu[0]["price"] == 7500
    assert client.get("/api/v1/catalog/menu/", {"channel": "INCONNU"}).status_code == 404

    response = client.post(
        f"/api/v1/catalog/products/{product.pk}/availability/",
        {"is_available": False},
        content_type="application/json",
    )
    assert response.json() == {"is_available": False}
    courier = login_as(UserFactory(username="yacouba", role="LIVREUR"))
    assert (
        courier.post(
            f"/api/v1/catalog/products/{product.pk}/availability/",
            {"is_available": True},
            content_type="application/json",
        ).status_code
        == 403
    )
