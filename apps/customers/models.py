"""Clients : téléphones, adresses avec repère, zone, consentement daté (EF-03, EF-12, T-13 à T-15)."""

from django.db import models

from apps.core.models import TimeStampedModel, ivorian_phone_validator
from apps.settings_app.models import DeliveryZone, Neighborhood


class CustomerQuerySet(models.QuerySet["Customer"]):
    def by_phone(self, number: str) -> "CustomerQuerySet":
        """Recherche sur les 10 chiffres (EF-03 : moins de 1 s, index unique sur le numéro)."""
        return self.filter(phones__number=number)


class Customer(TimeStampedModel):
    name = models.CharField("nom", max_length=120)
    notes = models.TextField("notes", blank=True)
    marketing_consent = models.BooleanField("accepte les messages commerciaux", default=False)
    marketing_consent_at = models.DateTimeField(
        "date du consentement",
        null=True,
        blank=True,
        help_text="EF-12, ENF-12 : consentement daté.",
    )
    is_anonymized = models.BooleanField(
        "anonymisé", default=False, help_text="RG-12 : clients inactifs depuis 3 ans."
    )
    last_order_at = models.DateTimeField("dernière commande", null=True, blank=True, db_index=True)

    objects = CustomerQuerySet.as_manager()

    class Meta:
        verbose_name = "client"
        verbose_name_plural = "clients"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def primary_phone(self) -> str:
        phones = list(self.phones.all())
        primary = next((p for p in phones if p.is_primary), phones[0] if phones else None)
        return primary.number if primary else ""


class CustomerPhone(TimeStampedModel):
    """Un numéro appartient à un seul client (index unique : recherche instantanée)."""

    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, related_name="phones", verbose_name="client"
    )
    number = models.CharField(
        "numéro", max_length=10, unique=True, validators=[ivorian_phone_validator]
    )
    is_primary = models.BooleanField("principal", default=False)

    class Meta:
        verbose_name = "téléphone"
        verbose_name_plural = "téléphones"
        ordering = ["-is_primary", "number"]
        indexes = [
            # Suggestions « commence par » dès 4 chiffres (LIKE '0707%') : opclass dédiée PostgreSQL.
            models.Index(
                fields=["number"],
                name="customer_phone_prefix_idx",
                opclasses=["varchar_pattern_ops"],
            ),
        ]

    def __str__(self) -> str:
        return self.number


class Address(TimeStampedModel):
    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, related_name="addresses", verbose_name="client"
    )
    label = models.CharField("libellé", max_length=40, blank=True, help_text="Maison, Bureau…")
    neighborhood = models.ForeignKey(
        Neighborhood,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="quartier",
    )
    zone = models.ForeignKey(
        DeliveryZone,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="zone",
    )
    details = models.CharField("adresse", max_length=200, blank=True)
    landmark = models.CharField(
        "point de repère",
        max_length=200,
        blank=True,
        help_text="Ex. « face à la pharmacie, portail vert » (EF-12).",
    )
    is_default = models.BooleanField("adresse par défaut", default=False)

    class Meta:
        verbose_name = "adresse"
        verbose_name_plural = "adresses"
        ordering = ["-is_default", "-updated_at"]

    def __str__(self) -> str:
        parts = [str(self.neighborhood) if self.neighborhood else "", self.landmark]
        return " · ".join(p for p in parts if p) or "Adresse"

    def save(self, *args, **kwargs) -> None:
        # La zone découle du quartier quand il est connu (RG-02).
        if self.neighborhood is not None and not self.zone_id:
            self.zone_id = self.neighborhood.zone_id
        super().save(*args, **kwargs)
