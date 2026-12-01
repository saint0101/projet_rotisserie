"""Mode dégradé papier : période de panne et ressaisie des bons (EF-57, T-60)."""

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Outage(TimeStampedModel):
    """Panne déclarée (internet, électricité, application) pendant laquelle on passe au papier."""

    started_at = models.DateTimeField("début")
    ended_at = models.DateTimeField("fin", null=True, blank=True)
    cause = models.CharField("cause", max_length=120, blank=True)
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name="déclarée par",
    )
    note = models.TextField("note", blank=True)

    class Meta:
        verbose_name = "panne"
        verbose_name_plural = "pannes"
        ordering = ["-started_at"]

    def __str__(self) -> str:
        return f"Panne du {self.started_at:%d/%m/%Y %H:%M}"
