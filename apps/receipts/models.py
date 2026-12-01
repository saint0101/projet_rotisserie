"""Justificatifs électroniques numérotés sans trou, RNE/FNE rattaché (EF-32 à EF-34, RG-09)."""

import secrets

from django.conf import settings
from django.db import models


def new_receipt_token() -> str:
    """Jeton du lien public : 256 bits aléatoires, non devinable."""
    return secrets.token_urlsafe(32)


class ReceiptCounter(models.Model):
    """Compteur annuel verrouillé par select_for_update dans la transaction d'émission (RG-09)."""

    year = models.PositiveSmallIntegerField("année", primary_key=True)
    last_number = models.PositiveIntegerField("dernier numéro", default=0)

    class Meta:
        verbose_name = "compteur de justificatifs"
        verbose_name_plural = "compteurs de justificatifs"

    def __str__(self) -> str:
        return f"{self.year} : {self.last_number}"


class ReceiptQuerySet(models.QuerySet["Receipt"]):
    def with_order(self) -> "ReceiptQuerySet":
        return self.select_related("order", "order__channel", "fiscal_recorded_by")

    def pending_fiscal(self) -> "ReceiptQuerySet":
        """« Reçus à émettre » : justificatif sans numéro RNE/FNE (EF-33), vide à la clôture du jour."""
        return self.filter(fiscal_number="")

    def with_fiscal(self) -> "ReceiptQuerySet":
        return self.exclude(fiscal_number="")


class Receipt(models.Model):
    """Justificatif d'une commande. Jamais supprimé : une erreur se corrige par un avoir (lot 2)."""

    class FiscalType(models.TextChoices):
        RNE = "RNE", "Reçu normalisé (RNE)"
        FNE = "FNE", "Facture normalisée (FNE)"

    order = models.OneToOneField(
        "orders.Order", on_delete=models.PROTECT, related_name="receipt", verbose_name="commande"
    )
    year = models.PositiveSmallIntegerField("année")
    number = models.PositiveIntegerField("numéro")
    issued_at = models.DateTimeField("émis le")
    token = models.CharField(
        "jeton du lien", max_length=64, unique=True, default=new_receipt_token, editable=False
    )
    expires_at = models.DateTimeField("lien valable jusqu'au")
    content = models.JSONField(
        "contenu figé",
        default=dict,
        help_text="Articles, totaux, paiement et mentions au moment de l'émission.",
    )
    pdf = models.FileField("PDF", upload_to="receipts/%Y/", blank=True)

    # RNE / FNE émis hors de l'outil puis rattaché (EF-33, Q-09)
    fiscal_type = models.CharField(
        "type de reçu normalisé", max_length=3, choices=FiscalType.choices, blank=True
    )
    fiscal_number = models.CharField("numéro RNE/FNE", max_length=60, blank=True)
    fiscal_recorded_at = models.DateTimeField("rattaché le", null=True, blank=True)
    fiscal_recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="rattaché par",
    )
    whatsapp_sent_at = models.DateTimeField("envoyé par WhatsApp le", null=True, blank=True)

    objects = ReceiptQuerySet.as_manager()

    class Meta:
        verbose_name = "justificatif"
        verbose_name_plural = "justificatifs"
        ordering = ["-year", "-number"]
        constraints = [
            models.UniqueConstraint(fields=["year", "number"], name="uniq_receipt_year_number"),
            models.UniqueConstraint(
                fields=["fiscal_number"],
                condition=~models.Q(fiscal_number=""),
                name="uniq_receipt_fiscal_number",
            ),
        ]

    def __str__(self) -> str:
        return self.display_number

    @property
    def display_number(self) -> str:
        return f"{self.year}-{self.number:06d}"

    @property
    def is_expired(self) -> bool:
        from django.utils import timezone

        return self.expires_at < timezone.now()
