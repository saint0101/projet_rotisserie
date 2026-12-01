"""Livraison : mode, livreur, tentatives, caisse des livreurs (EF-21 à EF-25, RG-06, RG-07)."""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import MoneyField, TimeStampedModel
from apps.settings_app.models import DeliveryMode


class CourierProfile(TimeStampedModel):
    """Informations propres à un livreur (utilisateur de rôle LIVREUR)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="courier_profile",
        verbose_name="livreur",
    )
    vehicle = models.CharField("véhicule", max_length=40, blank=True, help_text="Ex. « Moto 1 ».")
    is_available = models.BooleanField("disponible", default=True)

    class Meta:
        verbose_name = "livreur"
        verbose_name_plural = "livreurs"

    def __str__(self) -> str:
        return str(self.user)


class Delivery(TimeStampedModel):
    """Mode de livraison d'une commande à livrer (obligatoire avant le départ, EF-21)."""

    order = models.OneToOneField(
        "orders.Order", on_delete=models.PROTECT, related_name="delivery", verbose_name="commande"
    )
    mode = models.CharField("mode", max_length=20, choices=DeliveryMode.choices)
    courier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="deliveries",
        verbose_name="livreur interne",
    )
    yango_cost = models.PositiveIntegerField(
        "coût de la course Yango (F CFA)", null=True, blank=True, help_text="RG-06, KPI-21 (lot 2)."
    )
    assigned_at = models.DateTimeField("affectée le")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name="affectée par",
    )

    class Meta:
        verbose_name = "livraison"
        verbose_name_plural = "livraisons"
        constraints = [
            models.CheckConstraint(
                condition=~Q(mode=DeliveryMode.INTERNE) | Q(courier__isnull=False),
                name="delivery_internal_requires_courier",
                violation_error_message="Choisissez le livreur interne.",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.order} · {self.get_mode_display()}"


class DeliveryAttempt(TimeStampedModel):
    """Une tentative : départ puis livraison ou échec. Une nouvelle tentative suit un échec (CDC §5.2, Q-23)."""

    class Outcome(models.TextChoices):
        EN_COURS = "EN_COURS", "En cours"
        LIVREE = "LIVREE", "Livrée"
        ECHEC = "ECHEC", "Échec"

    delivery = models.ForeignKey(
        Delivery, on_delete=models.PROTECT, related_name="attempts", verbose_name="livraison"
    )
    number = models.PositiveSmallIntegerField("tentative n°", default=1)
    courier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="livreur",
    )
    departed_at = models.DateTimeField("départ")
    ended_at = models.DateTimeField("fin", null=True, blank=True)
    outcome = models.CharField(
        "résultat", max_length=10, choices=Outcome.choices, default=Outcome.EN_COURS
    )
    failure_reason = models.ForeignKey(
        "settings_app.Reason",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="motif d'échec",
    )
    note = models.CharField("note", max_length=200, blank=True)

    class Meta:
        verbose_name = "tentative de livraison"
        verbose_name_plural = "tentatives de livraison"
        ordering = ["delivery", "number"]
        constraints = [
            models.UniqueConstraint(fields=["delivery", "number"], name="uniq_attempt_number"),
            models.CheckConstraint(
                condition=~Q(outcome="ECHEC") | Q(failure_reason__isnull=False),
                name="attempt_failure_requires_reason",
                violation_error_message="Le motif d'échec est obligatoire.",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.delivery.order} · tentative {self.number}"


class CashSession(TimeStampedModel):
    """Caisse d'un livreur sur un service : espèces attendues / remises, clôture validée par le gérant (EF-25)."""

    class Status(models.TextChoices):
        OUVERTE = "OUVERTE", "Ouverte"
        A_VALIDER = "A_VALIDER", "À valider"
        CLOTUREE = "CLOTUREE", "Clôturée"

    courier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cash_sessions",
        verbose_name="livreur",
    )
    status = models.CharField(
        "statut", max_length=10, choices=Status.choices, default=Status.OUVERTE
    )
    opened_at = models.DateTimeField("ouverte le")
    closed_at = models.DateTimeField("clôturée le", null=True, blank=True)
    expected_amount = MoneyField("espèces attendues")
    remitted_amount = MoneyField("espèces remises")
    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="validée par",
    )
    validated_at = models.DateTimeField("validée le", null=True, blank=True)
    note = models.TextField("note", blank=True)

    class Meta:
        verbose_name = "caisse livreur"
        verbose_name_plural = "caisses livreurs"
        ordering = ["-opened_at"]
        constraints = [
            # Une seule caisse ouverte par livreur ; une caisse « à valider » n'empêche pas
            # d'en ouvrir une nouvelle (le service continue pendant que le gérant vérifie).
            models.UniqueConstraint(
                fields=["courier"],
                condition=Q(status="OUVERTE"),
                name="uniq_open_cash_session_per_courier",
            ),
        ]

    def __str__(self) -> str:
        return f"Caisse {self.courier} · {self.opened_at:%d/%m/%Y}"

    @property
    def difference(self) -> int:
        """Écart remis − attendu (négatif = manquant)."""
        return self.remitted_amount - self.expected_amount


class CashDeposit(TimeStampedModel):
    """Dépôt d'espèces en cours de service quand le plafond en poche est atteint (RG-07)."""

    session = models.ForeignKey(
        CashSession, on_delete=models.PROTECT, related_name="deposits", verbose_name="caisse"
    )
    amount = MoneyField("montant")
    received_at = models.DateTimeField("reçu le")
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name="reçu par",
    )
    note = models.CharField("note", max_length=200, blank=True)

    class Meta:
        verbose_name = "dépôt d'espèces"
        verbose_name_plural = "dépôts d'espèces"
        ordering = ["-received_at"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="deposit_amount_positive")
        ]

    def __str__(self) -> str:
        return f"{self.amount} F CFA"
