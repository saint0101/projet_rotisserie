"""Catalogue : catégories, produits, options, prix par canal (EF-13 à EF-15, T-09 à T-11).

Les identifiants des produits et des options sont stables : les fiches recettes du
lot 2 (RG-10) s'y rattacheront pour recalculer la consommation sur l'historique.
"""

from django.db import models

from apps.core.models import MoneyField, TimeStampedModel
from apps.settings_app.models import PriceList


class Category(TimeStampedModel):
    name = models.CharField("nom", max_length=60, unique=True)
    icon = models.SlugField(
        "icône", max_length=30, blank=True, help_text="Nom de l'icône du sprite."
    )
    sort_order = models.PositiveSmallIntegerField("ordre", default=0)
    is_active = models.BooleanField("active", default=True)

    class Meta:
        verbose_name = "catégorie"
        verbose_name_plural = "catégories"
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name


class OptionGroup(TimeStampedModel):
    """Groupe d'options partagé entre produits : Accompagnement, Sauce, Cuisson, Taille…"""

    name = models.CharField("nom", max_length=60, unique=True)
    is_required = models.BooleanField("choix obligatoire", default=True)
    max_choices = models.PositiveSmallIntegerField(
        "nombre de choix maximum", default=1, help_text="1 = choix unique."
    )
    sort_order = models.PositiveSmallIntegerField("ordre", default=0)

    class Meta:
        verbose_name = "groupe d'options"
        verbose_name_plural = "groupes d'options"
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name


class Option(TimeStampedModel):
    """Choix d'un groupe (ex. Attiéké +500). HYPOTHESE Q-28 : le supplément est le même sur tous les canaux."""

    group = models.ForeignKey(
        OptionGroup, on_delete=models.CASCADE, related_name="options", verbose_name="groupe"
    )
    name = models.CharField("nom", max_length=60)
    price_delta = MoneyField("supplément (F CFA)")
    is_default = models.BooleanField("choix par défaut", default=False)
    is_available = models.BooleanField("disponible", default=True)
    sort_order = models.PositiveSmallIntegerField("ordre", default=0)

    class Meta:
        verbose_name = "option"
        verbose_name_plural = "options"
        ordering = ["group", "sort_order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["group", "name"], name="uniq_option_group_name")
        ]

    def __str__(self) -> str:
        return f"{self.group.name} · {self.name}"


class ProductQuerySet(models.QuerySet["Product"]):
    def sellable(self) -> "ProductQuerySet":
        """Produits affichés dans la grille de saisie (actifs ; les épuisés restent visibles, grisés)."""
        return self.filter(is_active=True, category__is_active=True)

    def with_prices(self) -> "ProductQuerySet":
        return self.prefetch_related("prices")


class Product(TimeStampedModel):
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="products", verbose_name="catégorie"
    )
    name = models.CharField("nom", max_length=80, unique=True)
    short_name = models.CharField("nom court (cuisine)", max_length=40, blank=True)
    description = models.TextField("description", blank=True)
    photo = models.ImageField("photo", upload_to="catalog/", blank=True)
    option_groups = models.ManyToManyField(
        OptionGroup, blank=True, related_name="products", verbose_name="groupes d'options"
    )
    needs_preparation = models.BooleanField(
        "passe par la cuisine",
        default=True,
        help_text="Non pour une boisson : la commande peut passer « Prête » directement (CDC §5.2).",
    )
    is_available = models.BooleanField(
        "disponible", default=True, help_text="Décocher = épuisé (EF-14)."
    )
    is_active = models.BooleanField("actif", default=True)
    sort_order = models.PositiveSmallIntegerField("ordre", default=0)

    objects = ProductQuerySet.as_manager()

    class Meta:
        verbose_name = "produit"
        verbose_name_plural = "produits"
        ordering = ["category__sort_order", "sort_order", "name"]

    def __str__(self) -> str:
        return self.name

    @property
    def kitchen_name(self) -> str:
        return self.short_name or self.name

    @property
    def prices_map(self) -> dict[str, int]:
        """{"DIRECT": 3500, "GLOVO": 4000…} (utilise le prefetch « prices »)."""
        return {p.price_list: p.amount for p in self.prices.all()}

    def price_for(self, price_list: str) -> int | None:
        """Prix du produit pour une grille (RG-04). Repli sur le prix direct si la grille n'est pas renseignée."""
        prices = {p.price_list: p.amount for p in self.prices.all()}
        return prices.get(price_list, prices.get(PriceList.DIRECT))


class ProductPrice(TimeStampedModel):
    """Prix d'un produit pour une grille : direct, Yango Food, Glovo (EF-15)."""

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="prices", verbose_name="produit"
    )
    price_list = models.CharField("grille", max_length=12, choices=PriceList.choices)
    amount = MoneyField("prix (F CFA)")

    class Meta:
        verbose_name = "prix par canal"
        verbose_name_plural = "prix par canal"
        ordering = ["product", "price_list"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "price_list"], name="uniq_product_price_list"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product} · {self.get_price_list_display()} : {self.amount}"
