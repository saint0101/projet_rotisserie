"""Catalogue : prix par canal, épuisé, photos, grille de saisie (T-09 à T-11, EF-13 à EF-15)."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.audit.models import AuditAction, AuditLog
from apps.catalog import services
from apps.catalog.models import Product
from apps.settings_app.models import PriceList
from tests.factories import (
    CategoryFactory,
    ChannelFactory,
    OptionFactory,
    OptionGroupFactory,
    ProductFactory,
)

pytestmark = pytest.mark.django_db


def png(width=2000, height=1500):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (180, 75, 50)).save(buffer, format="PNG")
    return SimpleUploadedFile("photo.png", buffer.getvalue(), content_type="image/png")


def test_create_product_with_prices_and_audit(manager):
    product = Product(
        name="Poulet entier braisé", short_name="Poulet entier", category=CategoryFactory()
    )
    services.save_product(
        manager,
        product,
        prices={PriceList.DIRECT: 6500, PriceList.YANGO_FOOD: 7500, PriceList.GLOVO: None},
    )
    assert product.prices_map == {"DIRECT": 6500, "YANGO_FOOD": 7500}
    entry = AuditLog.objects.get(action=AuditAction.CATALOG_CHANGE)
    assert entry.after["prix"] == {"DIRECT": 6500, "YANGO_FOOD": 7500}


def test_price_change_is_audited_with_before_and_after(manager):
    product = ProductFactory(prices={PriceList.DIRECT: 3500, PriceList.GLOVO: 4000})
    services.save_product(
        manager,
        product,
        prices={PriceList.DIRECT: 3700, PriceList.YANGO_FOOD: None, PriceList.GLOVO: None},
    )
    entry = AuditLog.objects.get(action=AuditAction.PRICE_CHANGE)
    assert entry.before == {"Prix direct": 3500, "Prix Glovo": 4000}
    assert entry.after == {"Prix direct": 3700, "Prix Glovo": None}


def test_photo_is_resized_to_800px_webp(manager):
    product = ProductFactory()
    services.save_product(manager, product, prices={PriceList.DIRECT: 3500}, photo=png())
    product.refresh_from_db()
    assert product.photo.name.endswith(".webp")
    with Image.open(product.photo.path) as image:
        assert max(image.size) == 800
        assert image.format == "WEBP"
    services.save_product(manager, product, prices={PriceList.DIRECT: 3500}, remove_photo=True)
    assert not product.photo


def test_sold_out_toggle_is_immediate_and_audited(operator):
    product = ProductFactory()
    services.set_availability(operator, product, False)
    assert not Product.objects.get(pk=product.pk).is_available
    services.set_availability(operator, product, False)  # déjà épuisé : rien à tracer
    assert AuditLog.objects.filter(action=AuditAction.PRODUCT_AVAILABILITY).count() == 1


def test_make_everything_available(operator):
    ProductFactory(is_available=False)
    ProductFactory(is_available=False)
    ProductFactory(is_available=False, is_active=False)  # archivé : non concerné
    assert services.make_everything_available(operator) == 2


def test_menu_uses_channel_prices_and_flags_sold_out(django_assert_max_num_queries):
    glovo = ChannelFactory(code="GLOVO", label="Glovo", price_list=PriceList.GLOVO)
    group = OptionGroupFactory(name="Accompagnement")
    OptionFactory(group=group, name="Attiéké", price_delta=500, is_default=True)
    poulet = ProductFactory(name="Poulet", prices={PriceList.DIRECT: 6500, PriceList.GLOVO: 7500})
    poulet.option_groups.add(group)
    ProductFactory(name="Bissap", prices={PriceList.DIRECT: 500}, is_available=False)
    ProductFactory(name="Archivé", is_active=False)
    ProductFactory(name="Sans prix", prices={})

    with django_assert_max_num_queries(4):
        menu = services.menu_for_channel(glovo)
    by_name = {item.name: item for item in menu}
    assert set(by_name) == {"Poulet", "Bissap"}
    assert by_name["Poulet"].price == 7500  # RG-04
    assert by_name["Bissap"].price == 500  # pas de prix Glovo : prix direct
    assert not by_name["Bissap"].is_available
    assert by_name["Poulet"].groups[0].options[0].name == "Attiéké"
