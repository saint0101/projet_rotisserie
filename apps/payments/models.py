"""Paiements notés sur la commande, sans intégration au lot 1 (EF-27, EF-28, RG-07, RG-15)."""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import MoneyField, TimeStampedModel


class PaymentMethod(models.TextChoices):
    WAVE = "WAVE", "Wave"
    ORANGE_MONEY = "ORANGE_MONEY", "Orange Money"
    MTN_MOMO = "MTN_MOMO", "MTN MoMo"
    MOOV = "MOOV", "Moov Money"
    CARTE = "CARTE", "Carte"
    ESPECES = "ESPECES", "Espèces"
    PLATEFORME = "PLATEFORME", "Plateforme"


# Moyens pour lesquels une référence de transaction est obligatoire (EF-28).
METHODS_REQUIRING_REFERENCE = frozenset(
    {
        PaymentMethod.WAVE,
        PaymentMethod.ORANGE_MONEY,
        PaymentMethod.MTN_MOMO,
        PaymentMethod.MOOV,
        PaymentMethod.CARTE,
    }
)


class PaymentStatus(models.TextChoices):
    A_PAYER = "A_PAYER", "À payer"
    PAYE = "PAYE", "Payé"
    REMBOURSE = "REMBOURSE", "Remboursé"  # remboursement géré au lot 2 (EF-30)


class Payment(TimeStampedModel):
    """Un encaissement confirmé : mobile money (avec référence), espèces, carte ou plateforme."""

    order = models.ForeignKey(
        "orders.Order", on_delete=models.PROTECT, related_name="payments", verbose_name="commande"
    )
    method = models.CharField("moyen", max_length=14, choices=PaymentMethod.choices)
    amount = MoneyField("montant")
    reference = models.CharField("référence de transaction", max_length=60, blank=True)
    received_at = models.DateTimeField("encaissé le")
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name="confirmé par",
    )
    collected_by_courier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="encaissé par le livreur",
    )
    cash_session = models.ForeignKey(
        "delivery.CashSession",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payments",
        verbose_name="caisse livreur",
    )
    note = models.CharField("note", max_length=200, blank=True)

    class Meta:
        verbose_name = "encaissement"
        verbose_name_plural = "encaissements"
        ordering = ["-received_at"]
        constraints = [
            # RG-15 : une référence de transaction ne sert qu'une fois.
            models.UniqueConstraint(
                fields=["reference"],
                condition=~Q(reference=""),
                name="uniq_payment_reference",
                violation_error_message="Cette référence de transaction a déjà été utilisée.",
            ),
            # EF-28 : mobile money et carte exigent une référence.
            models.CheckConstraint(
                condition=~Q(method__in=sorted(METHODS_REQUIRING_REFERENCE)) | ~Q(reference=""),
                name="payment_reference_required",
                violation_error_message="La référence de transaction est obligatoire pour ce moyen de paiement.",
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="payment_amount_positive"),
        ]

    def __str__(self) -> str:
        return f"{self.get_method_display()} {self.amount} F CFA"
