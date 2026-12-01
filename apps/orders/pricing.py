"""Calcul du total d'une commande (EF-07, RG-03, RG-14, T-18). Fonctions pures, sans base de données.

    total = articles + frais de zone − remise
    - articles = Σ quantité × (prix du canal + suppléments d'options)
    - frais offerts dès que les articles atteignent le seuil paramétré (RG-03, désactivable)
    - remise en montant ou en pourcentage des articles (RG-14), jamais supérieure au montant dû
Tous les montants sont des entiers en F CFA (ENF-18).
"""

from dataclasses import dataclass
from enum import StrEnum


class DiscountKind(StrEnum):
    AMOUNT = "AMOUNT"
    PERCENT = "PERCENT"


@dataclass(frozen=True)
class Discount:
    kind: DiscountKind
    value: int

    def amount_for(self, items_total: int) -> int:
        if self.value < 0:
            raise PricingError("La remise ne peut pas être négative.")
        if self.kind == DiscountKind.PERCENT:
            if self.value > 100:
                raise PricingError("Une remise ne dépasse pas 100 %.")
            return items_total * self.value // 100  # arrondi au franc inférieur
        return self.value


@dataclass(frozen=True)
class PricedLine:
    quantity: int
    unit_price: int
    options_unit_total: int = 0

    @property
    def total(self) -> int:
        return self.quantity * (self.unit_price + self.options_unit_total)


@dataclass(frozen=True)
class Totals:
    items_total: int
    delivery_fee: int
    delivery_fee_waived: bool
    discount_amount: int
    total: int


class PricingError(ValueError):
    pass


def compute_totals(
    lines: list[PricedLine],
    *,
    zone_fee: int = 0,
    free_delivery_threshold: int | None = None,
    discount: Discount | None = None,
) -> Totals:
    """Calcule les montants d'une commande. Lève PricingError si les données sont incohérentes."""
    if not lines:
        raise PricingError("Ajoutez au moins un article.")
    for line in lines:
        if line.quantity < 1:
            raise PricingError("La quantité minimale est 1.")
        if line.unit_price < 0 or line.options_unit_total < 0 or zone_fee < 0:
            raise PricingError("Un montant ne peut pas être négatif.")

    items_total = sum(line.total for line in lines)
    waived = (
        zone_fee > 0
        and free_delivery_threshold is not None
        and items_total >= free_delivery_threshold
    )
    delivery_fee = 0 if waived else zone_fee
    discount_amount = discount.amount_for(items_total) if discount else 0
    if discount_amount > items_total + delivery_fee:
        raise PricingError("La remise dépasse le montant de la commande.")
    return Totals(
        items_total=items_total,
        delivery_fee=delivery_fee,
        delivery_fee_waived=waived,
        discount_amount=discount_amount,
        total=items_total + delivery_fee - discount_amount,
    )
