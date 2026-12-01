"""Fixtures pytest partagées par tous les tests (apps/*/tests et tests/)."""

import pytest
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_totp.models import TOTPDevice

from tests.factories import UserFactory


@pytest.fixture
def operator(db):
    user = UserFactory(username="awa", role="OPERATEUR")
    user.set_pin("2580")
    user.save()
    return user


@pytest.fixture
def manager(db):
    user = UserFactory(username="akissi", first_name="Akissi", last_name="Bamba", role="GERANT")
    user.set_password("Mot-de-passe-solide-2026")
    user.set_pin("7391")
    user.save()
    return user


@pytest.fixture
def manager_device(manager):
    return TOTPDevice.objects.create(user=manager, name="Test", confirmed=True)


@pytest.fixture
def login_as(client):
    """login_as(user) connecte le client ; pour un gérant, la 2FA est validée (sauf otp=False)."""

    def _login(user, *, otp: bool = True):
        client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")
        if user.role == "GERANT" and otp:
            device = TOTPDevice.objects.filter(
                user=user, confirmed=True
            ).first() or TOTPDevice.objects.create(user=user, name="Test", confirmed=True)
            session = client.session
            session[DEVICE_ID_SESSION_KEY] = device.persistent_id
            session.save()
        return client

    return _login


@pytest.fixture
def shop(db):
    """Petit restaurant complet : canaux, zone, client avec adresse, produits et options, motifs."""
    from types import SimpleNamespace

    from apps.customers.models import Address
    from apps.settings_app.models import BusinessSettings, Channel, DeliveryMode, PriceList, Reason
    from tests.factories import (
        CategoryFactory,
        CustomerFactory,
        CustomerPhoneFactory,
        NeighborhoodFactory,
        OptionFactory,
        OptionGroupFactory,
        ProductFactory,
        ZoneFactory,
    )

    settings_ = BusinessSettings.load()
    settings_.free_delivery_threshold = 15000
    settings_.save()
    phone = Channel.objects.create(
        code="TELEPHONE",
        label="Téléphone",
        color_key="telephone",
        default_delivery_mode=DeliveryMode.INTERNE,
    )
    glovo = Channel.objects.create(
        code="GLOVO",
        label="Glovo",
        price_list=PriceList.GLOVO,
        is_platform=True,
        color_key="glovo",
        default_delivery_mode=DeliveryMode.COURSIER_PLATEFORME,
    )
    counter = Channel.objects.create(
        code="COMPTOIR", label="Comptoir", is_counter=True, color_key="comptoir"
    )
    zone = ZoneFactory(code="cocody", name="Cocody", fee=1000, travel_minutes=15)
    customer = CustomerFactory(name="Aya Kouassi")
    CustomerPhoneFactory(customer=customer, number="0707123456")
    address = Address.objects.create(
        customer=customer,
        neighborhood=NeighborhoodFactory(name="Riviera 3", zone=zone),
        landmark="Portail vert",
        is_default=True,
    )
    poulets = CategoryFactory(name="Poulets")
    accomp = OptionGroupFactory(name="Accompagnement", is_required=True)
    sans = OptionFactory(group=accomp, name="Sans", price_delta=0, is_default=True)
    attieke = OptionFactory(group=accomp, name="Attiéké", price_delta=500)
    poulet = ProductFactory(
        name="Poulet entier",
        category=poulets,
        prices={PriceList.DIRECT: 6500, PriceList.GLOVO: 7500},
    )
    poulet.option_groups.add(accomp)
    demi = ProductFactory(
        name="Demi-poulet", category=poulets, prices={PriceList.DIRECT: 3500, PriceList.GLOVO: 4000}
    )
    demi.option_groups.add(accomp)
    bissap = ProductFactory(
        name="Bissap",
        category=CategoryFactory(name="Boissons"),
        needs_preparation=False,
        prices={PriceList.DIRECT: 500},
    )
    reasons = SimpleNamespace(
        cancel=Reason.objects.create(
            kind=Reason.Kind.CANCELLATION, code="client", label="Client a annulé"
        ),
        other=Reason.objects.create(
            kind=Reason.Kind.CANCELLATION, code="autre", label="Autre", requires_note=True
        ),
        discount=Reason.objects.create(
            kind=Reason.Kind.DISCOUNT, code="fidele", label="Client fidèle"
        ),
        failure=Reason.objects.create(
            kind=Reason.Kind.DELIVERY_FAILURE, code="injoignable", label="Client injoignable"
        ),
    )
    return SimpleNamespace(
        settings=settings_,
        phone=phone,
        glovo=glovo,
        counter=counter,
        zone=zone,
        customer=customer,
        address=address,
        poulet=poulet,
        demi=demi,
        bissap=bissap,
        accomp=accomp,
        sans=sans,
        attieke=attieke,
        reasons=reasons,
    )
