from django.core.validators import RegexValidator
from django.db import models


class TimeStampedModel(models.Model):
    """Base abstraite : tous les modèles métier portent created_at / updated_at."""

    created_at = models.DateTimeField("créé le", auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField("modifié le", auto_now=True)

    class Meta:
        abstract = True


class MoneyField(models.PositiveIntegerField):
    """Montant en francs CFA, entier positif (jamais de float, ENF-18)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("default", 0)
        super().__init__(*args, **kwargs)


# Numéro ivoirien : 10 chiffres (ENF-18), ex. 0707123456
ivorian_phone_validator = RegexValidator(
    regex=r"^\d{10}$",
    message="Le numéro doit comporter exactement 10 chiffres.",
)
