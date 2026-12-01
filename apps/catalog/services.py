"""Règles métier du catalogue (EF-13 à EF-15, T-09 à T-11).

- Une modification est lue directement en base par la grille de saisie : elle
  apparaît sans redémarrage (EF-13).
- Les changements de prix et de disponibilité sont tracés dans l'audit (EF-55).
- Les photos sont réduites à 800 px en WebP (pages légères en 3G, ENF-04).
"""

import io
from dataclasses import dataclass, field
from typing import Any

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.db.models import Prefetch
from django.http import HttpRequest
from django.utils.text import slugify
from PIL import Image, ImageOps

from apps.audit.models import AuditAction
from apps.audit.services import changes, record, snapshot
from apps.core import realtime
from apps.settings_app.models import Channel, PriceList

from .models import Option, OptionGroup, Product, ProductPrice

PRODUCT_FIELDS = (
    "name",
    "short_name",
    "category",
    "description",
    "needs_preparation",
    "is_available",
    "is_active",
    "sort_order",
)
PHOTO_MAX_PX = 800


# ------------------------------------------------------------------ photos
def optimize_photo(upload: UploadedFile, name: str) -> ContentFile:
    """Recadre l'orientation EXIF, réduit à 800 px et convertit en WebP (≈ 40 à 80 Ko)."""
    upload.seek(0)  # la validation du formulaire a déjà lu le fichier
    image = ImageOps.exif_transpose(Image.open(upload))
    image.thumbnail((PHOTO_MAX_PX, PHOTO_MAX_PX))
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="WEBP", quality=80, method=4)
    return ContentFile(buffer.getvalue(), name=f"{slugify(name) or 'produit'}.webp")


# ------------------------------------------------------------ produits
def _prices_of(product: Product) -> dict[str, int]:
    return {p.price_list: p.amount for p in product.prices.all()}


@transaction.atomic
def save_product(
    actor: Any,
    product: Product,
    *,
    prices: dict[str, int | None],
    option_groups: list[OptionGroup] | None = None,
    photo: UploadedFile | None = None,
    remove_photo: bool = False,
    request: HttpRequest | None = None,
) -> Product:
    """Crée ou modifie un produit, ses prix par canal (T-11) et ses options proposées."""
    created = product.pk is None
    before = {} if created else snapshot(Product.objects.get(pk=product.pk), PRODUCT_FIELDS)
    before_prices = {} if created else _prices_of(product)

    if remove_photo and product.photo:
        product.photo.delete(save=False)
    if photo is not None:
        if product.photo:
            product.photo.delete(save=False)
        product.photo = optimize_photo(photo, product.name)
    product.save()
    if option_groups is not None:
        product.option_groups.set(option_groups)

    for price_list, amount in prices.items():
        if amount is None:
            ProductPrice.objects.filter(product=product, price_list=price_list).delete()
        else:
            ProductPrice.objects.update_or_create(
                product=product, price_list=price_list, defaults={"amount": amount}
            )

    after = snapshot(product, PRODUCT_FIELDS)
    if created:
        record(
            actor,
            AuditAction.CATALOG_CHANGE,
            product,
            after={**after, "prix": _prices_of(product)},
            reason="Nouveau produit",
            request=request,
        )
    else:
        old, new = changes(before, after)
        if new:
            record(
                actor, AuditAction.CATALOG_CHANGE, product, before=old, after=new, request=request
            )
        new_prices = _prices_of(product)
        if new_prices != before_prices:
            keys = sorted(set(before_prices) | set(new_prices))
            old_p, new_p = changes(
                {PriceList(k).label: before_prices.get(k) for k in keys},
                {PriceList(k).label: new_prices.get(k) for k in keys},
            )
            record(
                actor, AuditAction.PRICE_CHANGE, product, before=old_p, after=new_p, request=request
            )
    return product


@transaction.atomic
def set_availability(
    actor: Any, product: Product, available: bool, *, request: HttpRequest | None = None
) -> Product:
    """Épuisé / disponible en 1 clic, depuis la cuisine ou le poste opérateur (EF-14, T-10)."""
    if product.is_available == available:
        return product
    product.is_available = available
    product.save(update_fields=["is_available", "updated_at"])
    record(
        actor,
        AuditAction.PRODUCT_AVAILABILITY,
        product,
        before={"disponible": not available},
        after={"disponible": available},
        request=request,
    )
    realtime.broadcast("catalog.availability", product_id=product.pk, available=available)
    return product


@transaction.atomic
def make_everything_available(actor: Any, *, request: HttpRequest | None = None) -> int:
    """« Tout remettre » en début de service."""
    sold_out = list(Product.objects.filter(is_active=True, is_available=False))
    for product in sold_out:
        set_availability(actor, product, True, request=request)
    return len(sold_out)


# --------------------------------------------------------- grille de saisie
@dataclass
class MenuOption:
    id: int
    name: str
    price_delta: int
    is_default: bool
    is_available: bool


@dataclass
class MenuGroup:
    id: int
    name: str
    is_required: bool
    max_choices: int
    options: list[MenuOption] = field(default_factory=list)


@dataclass
class MenuItem:
    id: int
    name: str
    short_name: str
    category: str
    price: int
    is_available: bool
    photo_url: str
    groups: list[MenuGroup] = field(default_factory=list)


def menu_for_channel(channel: Channel) -> list[MenuItem]:
    """Grille de saisie au prix du canal (RG-04). Trois requêtes, quel que soit le nombre de produits."""
    products = (
        Product.objects.sellable()
        .select_related("category")
        .prefetch_related(
            "prices",
            Prefetch(
                "option_groups",
                queryset=OptionGroup.objects.prefetch_related(
                    Prefetch("options", queryset=Option.objects.order_by("sort_order", "name"))
                ),
            ),
        )
        .order_by("category__sort_order", "sort_order", "name")
    )
    items = []
    for product in products:
        price = product.price_for(channel.price_list)
        if price is None:
            continue  # produit sans prix : pas vendable
        items.append(
            MenuItem(
                id=product.pk,
                name=product.name,
                short_name=product.kitchen_name,
                category=product.category.name,
                price=price,
                is_available=product.is_available,
                photo_url=product.photo.url if product.photo else "",
                groups=[
                    MenuGroup(
                        g.pk,
                        g.name,
                        g.is_required,
                        g.max_choices,
                        [
                            MenuOption(o.pk, o.name, o.price_delta, o.is_default, o.is_available)
                            for o in g.options.all()
                        ],
                    )
                    for g in product.option_groups.all()
                ],
            )
        )
    return items


# ------------------------------------------------------- groupes d'options
@transaction.atomic
def save_option_group(
    actor: Any, group_form: Any, option_formset: Any, *, request: HttpRequest | None = None
) -> list[str]:
    """Enregistre un groupe et ses options. Une option déjà vendue n'est jamais supprimée
    (historique des commandes, stock du lot 2) : elle est retirée de la vente. Renvoie les avertissements."""
    from apps.orders.models import OrderLineOption

    warnings = []
    created = group_form.instance.pk is None
    group = group_form.save()
    option_formset.instance = group
    for form in option_formset.forms:
        if not form.has_changed() and form.instance.pk is None:
            continue
        if option_formset.can_delete and form.cleaned_data.get("DELETE") and form.instance.pk:
            option = form.instance
            if OrderLineOption.objects.filter(option=option).exists():
                option.is_available = False
                option.save(update_fields=["is_available", "updated_at"])
                warnings.append(
                    f"« {option.name} » figure dans des commandes : retirée de la vente au lieu d'être supprimée."
                )
            else:
                option.delete()
            continue
        if form.cleaned_data.get("name"):
            option = form.save(commit=False)
            option.group = group
            option.save()
    record(
        actor,
        AuditAction.CATALOG_CHANGE,
        group,
        reason="Création des options" if created else "Options modifiées",
        after={"options": [f"{o.name} (+{o.price_delta})" for o in group.options.all()]},
        request=request,
    )
    return warnings
