"""Fixtures pytest partagées par tous les tests (apps/*/tests et tests/)."""

import pytest
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_totp.models import TOTPDevice

from tests.factories import UserFactory


@pytest.fixture(autouse=True)
def _clear_cache():
    """Compteurs d'essais (code du gérant, 2FA) dans le cache : repartir de zéro à chaque test."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def terminal(client, db):
    """Le client devient un terminal enregistré par le gérant (poste « Caisse 1 »)."""
    from django.core.signing import get_cookie_signer

    from apps.accounts.middleware import WORKSTATION_COOKIE
    from apps.accounts.models import Workstation

    workstation, _ = Workstation.objects.get_or_create(name="Caisse 1", defaults={"kind": "CAISSE"})
    client.cookies[WORKSTATION_COOKIE] = get_cookie_signer(salt=WORKSTATION_COOKIE + "poste").sign(
        str(workstation.pk)
    )
    return workstation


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
        waiver=Reason.objects.create(
            kind=Reason.Kind.PAYMENT_WAIVER, code="offert", label="Offert par le gérant"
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


@pytest.fixture
def courier(db):
    """Livreur interne (PIN 1357)."""
    from apps.delivery.models import CourierProfile

    user = UserFactory(username="yacouba", first_name="Yacouba", last_name="Sylla", role="LIVREUR")
    user.set_pin("1357")
    user.save()
    CourierProfile.objects.create(user=user, vehicle="Moto 1")
    return user


@pytest.fixture
def kitchen_user(db):
    return UserFactory(username="moussa", role="CUISINE")


@pytest.fixture
def ready_order(shop, operator, kitchen_user, courier):
    """Fabrique : commande téléphone prête, confiée au livreur interne (à payer)."""
    import uuid

    from apps.delivery import services as delivery_services
    from apps.orders import services, transitions

    def _make(*, quantity: int = 1, assign: bool = True, **extra):
        data = {
            "client_uuid": uuid.uuid4(),
            "channel": "TELEPHONE",
            "customer_id": shop.customer.pk,
            "lines": [{"product_id": shop.poulet.pk, "quantity": quantity}],
        }
        data.update(extra)
        order = services.create_order(operator, data)[0]
        transitions.apply(order.pk, "EN_PREPARATION", kitchen_user)
        order = transitions.apply(order.pk, "PRETE", kitchen_user)
        if assign:
            delivery_services.assign(order.pk, operator, mode="INTERNE", courier_id=courier.pk)
        return order

    return _make
