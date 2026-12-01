"""Calcul du total (T-18, EF-07) : « juste sur 10 cas de test, dont la livraison offerte au-delà du seuil »."""

import pytest

from apps.orders.pricing import Discount, DiscountKind, PricedLine, PricingError, compute_totals

POULET = PricedLine(1, 6500)  # poulet entier, prix direct
DEMI_ATTIEKE = PricedLine(2, 3500, 500)  # 2 demi-poulets + attiéké
BISSAP = PricedLine(3, 500)


@pytest.mark.parametrize(
    ("lines", "kwargs", "expected"),
    [
        # 1. un article, sans livraison (comptoir)
        ([POULET], {}, (6500, 0, False, 0, 6500)),
        # 2. livraison : frais de zone ajoutés
        (
            [POULET],
            {"zone_fee": 1500, "free_delivery_threshold": 15000},
            (6500, 1500, False, 0, 8000),
        ),
        # 3. options et quantités : 2 × (3 500 + 500)
        ([DEMI_ATTIEKE], {"zone_fee": 1000}, (8000, 1000, False, 0, 9000)),
        # 4. plusieurs lignes
        ([POULET, DEMI_ATTIEKE, BISSAP], {"zone_fee": 1000}, (16000, 1000, False, 0, 17000)),
        # 5. livraison offerte au-delà du seuil (RG-03) : 16 000 ≥ 15 000
        (
            [POULET, DEMI_ATTIEKE, BISSAP],
            {"zone_fee": 1000, "free_delivery_threshold": 15000},
            (16000, 0, True, 0, 16000),
        ),
        # 6. pile au seuil : offerte (« dès 15 000 »)
        (
            [PricedLine(1, 15000)],
            {"zone_fee": 2000, "free_delivery_threshold": 15000},
            (15000, 0, True, 0, 15000),
        ),
        # 7. juste sous le seuil : payante
        (
            [PricedLine(1, 14999)],
            {"zone_fee": 2000, "free_delivery_threshold": 15000},
            (14999, 2000, False, 0, 16999),
        ),
        # 8. règle désactivée (seuil vide)
        (
            [PricedLine(1, 50000)],
            {"zone_fee": 2000, "free_delivery_threshold": None},
            (50000, 2000, False, 0, 52000),
        ),
        # 9. remise en montant (RG-14)
        (
            [POULET],
            {"zone_fee": 1500, "discount": Discount(DiscountKind.AMOUNT, 1000)},
            (6500, 1500, False, 1000, 7000),
        ),
        # 10. remise en pourcentage des articles, arrondie au franc inférieur : 10 % de 6 500
        (
            [POULET],
            {"zone_fee": 1500, "discount": Discount(DiscountKind.PERCENT, 10)},
            (6500, 1500, False, 650, 7350),
        ),
        # 11. pourcentage avec arrondi : 15 % de 8 000 = 1 200 ; 7 % de 6 500 = 455
        (
            [PricedLine(1, 6500)],
            {"discount": Discount(DiscountKind.PERCENT, 7)},
            (6500, 0, False, 455, 6045),
        ),
        # 12. remise sur commande à livraison offerte
        (
            [PricedLine(1, 20000)],
            {
                "zone_fee": 2000,
                "free_delivery_threshold": 15000,
                "discount": Discount(DiscountKind.AMOUNT, 2000),
            },
            (20000, 0, True, 2000, 18000),
        ),
        # 13. commande offerte en totalité (100 %) : total 0, frais restent dus
        (
            [POULET],
            {"zone_fee": 1000, "discount": Discount(DiscountKind.PERCENT, 100)},
            (6500, 1000, False, 6500, 1000),
        ),
        # 14. plateforme : pas de frais de la Rôtisserie (RG-04)
        (
            [PricedLine(2, 7500)],
            {"zone_fee": 0, "free_delivery_threshold": 15000},
            (15000, 0, False, 0, 15000),
        ),
    ],
)
def test_compute_totals(lines, kwargs, expected):
    t = compute_totals(lines, **kwargs)
    assert (
        t.items_total,
        t.delivery_fee,
        t.delivery_fee_waived,
        t.discount_amount,
        t.total,
    ) == expected
    assert t.total == t.items_total + t.delivery_fee - t.discount_amount


@pytest.mark.parametrize(
    ("lines", "kwargs", "message"),
    [
        ([], {}, "au moins un article"),
        ([PricedLine(0, 6500)], {}, "quantité minimale"),
        ([PricedLine(1, -5)], {}, "négatif"),
        ([POULET], {"discount": Discount(DiscountKind.AMOUNT, 9000)}, "dépasse"),
        ([POULET], {"discount": Discount(DiscountKind.PERCENT, 120)}, "100 %"),
        ([POULET], {"discount": Discount(DiscountKind.AMOUNT, -1)}, "négative"),
    ],
)
def test_invalid_inputs_are_refused(lines, kwargs, message):
    with pytest.raises(PricingError, match=message):
        compute_totals(lines, **kwargs)
