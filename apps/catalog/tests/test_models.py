"""Catalogue : prix par canal (EF-15, RG-04)."""

import pytest
from django.db import IntegrityError, transaction

from apps.catalog.models import Product, ProductPrice
from apps.settings_app.models import PriceList
from tests.factories import ProductFactory

pytestmark = pytest.mark.django_db


def test_price_for_each_channel_price_list():
    product = ProductFactory(
        prices={PriceList.DIRECT: 6500, PriceList.YANGO_FOOD: 7500, PriceList.GLOVO: 7600}
    )
    product = Product.objects.with_prices().get(pk=product.pk)
    assert product.price_for(PriceList.DIRECT) == 6500
    assert product.price_for(PriceList.YANGO_FOOD) == 7500
    assert product.price_for(PriceList.GLOVO) == 7600


def test_missing_channel_price_falls_back_to_direct_price():
    product = ProductFactory(prices={PriceList.DIRECT: 3500})
    assert product.price_for(PriceList.GLOVO) == 3500


def test_one_price_per_product_and_price_list():
    product = ProductFactory(prices={PriceList.DIRECT: 3500})
    with pytest.raises(IntegrityError), transaction.atomic():
        ProductPrice.objects.create(product=product, price_list=PriceList.DIRECT, amount=4000)


def test_sellable_excludes_inactive_products_but_keeps_sold_out_ones():
    ProductFactory(name="Actif")
    ProductFactory(name="Épuisé", is_available=False)
    ProductFactory(name="Archivé", is_active=False)
    assert set(Product.objects.sellable().values_list("name", flat=True)) == {"Actif", "Épuisé"}
