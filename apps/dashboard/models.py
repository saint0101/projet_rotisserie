"""Rapprochement des plateformes et de la caisse : couverture de saisie KPI-16 (T-49)."""

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.core.models import MoneyField, TimeStampedModel


class ChannelStatement(TimeStampedModel):
    """Totaux d'un relevé externe (Yango, Glovo, caisse) saisis par le gérant pour une période."""

    channel = models.ForeignKey(
        "settings_app.Channel", on_delete=models.PROTECT, related_name="+", verbose_name="canal"
    )
    period_start = models.DateField("du")
    period_end = models.DateField("au")
    declared_orders = models.PositiveIntegerField("commandes du relevé")
    declared_amount = MoneyField("montant du relevé")
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name="saisi par",
    )
    note = models.TextField("note", blank=True)

    class Meta:
        verbose_name = "relevé de canal"
        verbose_name_plural = "relevés de canaux"
        ordering = ["-period_start", "channel"]
        constraints = [
            models.UniqueConstraint(
                fields=["channel", "period_start", "period_end"], name="uniq_statement_period"
            ),
            models.CheckConstraint(
                condition=Q(period_end__gte=F("period_start")), name="statement_period_valid"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.channel} · {self.period_start:%d/%m} au {self.period_end:%d/%m}"
