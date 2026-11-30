from django.db import models


class TimeStampedModel(models.Model):
    """Base abstraite : tous les modèles métier portent created_at / updated_at."""

    created_at = models.DateTimeField("créé le", auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField("modifié le", auto_now=True)

    class Meta:
        abstract = True
