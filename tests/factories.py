"""Factories factory_boy partagées par les tests de toutes les apps."""

import factory
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.catalog.models import Category, Option, OptionGroup, Product, ProductPrice
from apps.core.utils import service_date
from apps.customers.models import Customer, CustomerPhone
from apps.orders.models import Order, OrderLine
from apps.settings_app.models import Channel, DeliveryZone, Neighborhood, PriceList, Reason


class UserFactory(factory.django.DjangoModelFactory[User]):
    class Meta:
        model = User
        django_get_or_create = ("username",)

    username = factory.Sequence(lambda n: f"user{n}")
    first_name = "Awa"
    last_name = "Koné"
    role = Role.OPERATEUR


class ChannelFactory(factory.django.DjangoModelFactory[Channel]):
    class Meta:
        model = Channel
        django_get_or_create = ("code",)

    code = "TELEPHONE"
    label = "Téléphone"
    price_list = PriceList.DIRECT


class ZoneFactory(factory.django.DjangoModelFactory[DeliveryZone]):
    class Meta:
        model = DeliveryZone
        django_get_or_create = ("code",)

    code = factory.Sequence(lambda n: f"zone-{n}")
    name = factory.Sequence(lambda n: f"Zone {n}")
    fee = 1000
    travel_minutes = 15


class NeighborhoodFactory(factory.django.DjangoModelFactory[Neighborhood]):
    class Meta:
        model = Neighborhood

    name = factory.Sequence(lambda n: f"Quartier {n}")
    zone = factory.SubFactory(ZoneFactory)


class ReasonFactory(factory.django.DjangoModelFactory[Reason]):
    class Meta:
        model = Reason

    kind = Reason.Kind.CANCELLATION
    code = factory.Sequence(lambda n: f"motif-{n}")
    label = "Client a annulé"


class CategoryFactory(factory.django.DjangoModelFactory[Category]):
    class Meta:
        model = Category
        django_get_or_create = ("name",)

    name = "Poulets"


class ProductFactory(factory.django.DjangoModelFactory[Product]):
    class Meta:
        model = Product
        skip_postgeneration_save = True

    category = factory.SubFactory(CategoryFactory)
    name = factory.Sequence(lambda n: f"Produit {n}")

    @factory.post_generation
    def prices(self, create, extracted, **kwargs):
        if not create:
            return
        for price_list, amount in (
            {PriceList.DIRECT: 3500} if extracted is None else extracted
        ).items():
            ProductPrice.objects.create(product=self, price_list=price_list, amount=amount)


class OptionGroupFactory(factory.django.DjangoModelFactory[OptionGroup]):
    class Meta:
        model = OptionGroup

    name = factory.Sequence(lambda n: f"Groupe {n}")


class OptionFactory(factory.django.DjangoModelFactory[Option]):
    class Meta:
        model = Option

    group = factory.SubFactory(OptionGroupFactory)
    name = factory.Sequence(lambda n: f"Option {n}")
    price_delta = 500


class CustomerFactory(factory.django.DjangoModelFactory[Customer]):
    class Meta:
        model = Customer

    name = "Aya Kouassi"


class CustomerPhoneFactory(factory.django.DjangoModelFactory[CustomerPhone]):
    class Meta:
        model = CustomerPhone

    customer = factory.SubFactory(CustomerFactory)
    number = factory.Sequence(lambda n: f"07{n:08d}")
    is_primary = True


class OrderFactory(factory.django.DjangoModelFactory[Order]):
    """Commande validée cohérente : total = articles + frais − remise."""

    class Meta:
        model = Order

    channel = factory.SubFactory(ChannelFactory)
    created_by = factory.SubFactory(UserFactory)
    opened_at = factory.LazyFunction(timezone.now)
    validated_at = factory.LazyAttribute(lambda o: o.opened_at)
    service_date = factory.LazyAttribute(lambda o: service_date(o.opened_at))
    daily_number = factory.Sequence(lambda n: n + 1)
    status = "VALIDEE"
    items_total = 3500
    delivery_fee = 1000
    discount_amount = 0
    total = factory.LazyAttribute(lambda o: o.items_total + o.delivery_fee - o.discount_amount)


class OrderLineFactory(factory.django.DjangoModelFactory[OrderLine]):
    class Meta:
        model = OrderLine

    order = factory.SubFactory(OrderFactory)
    product = factory.SubFactory(ProductFactory)
    product_name = factory.LazyAttribute(lambda o: o.product.name)
    quantity = 1
    unit_price = 3500
    options_unit_total = 0
    line_total = factory.LazyAttribute(lambda o: o.quantity * (o.unit_price + o.options_unit_total))
