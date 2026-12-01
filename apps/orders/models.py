"""Commandes, lignes, options choisies, historique des statuts (EF-01 à EF-10, EF-39, CDC §5).

Les prix, noms et adresses sont recopiés (« snapshot ») dans la commande : modifier le
catalogue ou la fiche client ne change jamais une commande passée.
Les horodatages t_* du CDC sont des colonnes dédiées, protégées en base par un trigger
PostgreSQL : une fois écrites, elles ne changent plus (EF-39).
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.core.models import MoneyField, TimeStampedModel
from apps.payments.models import PaymentMethod, PaymentStatus


class OrderStatus(models.TextChoices):
    """8 statuts internes (CDC §5.1)."""

    BROUILLON = "BROUILLON", "Brouillon"
    VALIDEE = "VALIDEE", "Validée"
    EN_PREPARATION = "EN_PREPARATION", "En préparation"
    PRETE = "PRETE", "Prête"
    EN_LIVRAISON = "EN_LIVRAISON", "En livraison"  # HYPOTHESE Q-22
    LIVREE = "LIVREE", "Livrée"
    ECHEC = "ECHEC", "Échec"
    ANNULEE = "ANNULEE", "Annulée"


# Libellés affichés selon R2 (CDC §5.1) : « En cours / Prête / Livrée » + cas particuliers.
STATUS_DISPLAY = {
    OrderStatus.BROUILLON: "Non transmis",
    OrderStatus.VALIDEE: "En cours",
    OrderStatus.EN_PREPARATION: "En cours",
    OrderStatus.PRETE: "Prête",
    OrderStatus.EN_LIVRAISON: "Prête · partie",
    OrderStatus.LIVREE: "Livrée",
    OrderStatus.ECHEC: "Échec",
    OrderStatus.ANNULEE: "Annulée",
}
FINAL_STATUSES = frozenset({OrderStatus.LIVREE, OrderStatus.ANNULEE})


class Fulfillment(models.TextChoices):
    LIVRAISON = "LIVRAISON", "Livraison"
    RETRAIT = "RETRAIT", "À emporter / sur place"  # comptoir et retrait (EF-02, Q-11 maquette)


class OrderQuerySet(models.QuerySet["Order"]):
    def with_details(self) -> "OrderQuerySet":
        """Tout ce qu'il faut pour afficher une commande sans requête N+1 (ENF-06)."""
        return self.select_related("channel", "customer", "delivery_zone").prefetch_related(
            "lines__options"
        )

    def for_service_date(self, day) -> "OrderQuerySet":
        return self.filter(service_date=day)

    def in_kitchen_queue(self) -> "OrderQuerySet":
        return self.filter(status__in=[OrderStatus.VALIDEE, OrderStatus.EN_PREPARATION]).order_by(
            "validated_at"
        )


class Order(TimeStampedModel):
    # --- Identifiants (RG-09)
    public_id = models.UUIDField(
        "identifiant public", default=uuid.uuid4, unique=True, editable=False
    )
    client_uuid = models.UUIDField(
        "clé d'idempotence",
        null=True,
        blank=True,
        unique=True,
        help_text="T-24 : renvoyée par le navigateur, évite les doublons après une coupure.",
    )
    service_date = models.DateField("jour de service", db_index=True)
    daily_number = models.PositiveSmallIntegerField("numéro du jour")

    # --- Canal, client, mode
    channel = models.ForeignKey(
        "settings_app.Channel",
        on_delete=models.PROTECT,
        related_name="orders",
        verbose_name="canal",
    )
    fulfillment = models.CharField(
        "mode", max_length=10, choices=Fulfillment.choices, default=Fulfillment.LIVRAISON
    )
    customer = models.ForeignKey(
        "customers.Customer",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="orders",
        verbose_name="client",
    )
    customer_name = models.CharField("nom du client", max_length=120, blank=True)
    customer_phone = models.CharField(
        "téléphone du client", max_length=10, blank=True, db_index=True
    )

    # --- Adresse de livraison (snapshot)
    address = models.ForeignKey(
        "customers.Address",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="adresse",
    )
    delivery_zone = models.ForeignKey(
        "settings_app.DeliveryZone",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="zone",
    )
    delivery_neighborhood = models.CharField("quartier", max_length=80, blank=True)
    delivery_details = models.CharField("adresse", max_length=200, blank=True)
    delivery_landmark = models.CharField("repère", max_length=200, blank=True)

    # --- Statut
    status = models.CharField(
        "statut",
        max_length=16,
        choices=OrderStatus.choices,
        default=OrderStatus.BROUILLON,
        db_index=True,
    )

    # --- Montants en F CFA (EF-07, RG-03, RG-14)
    items_total = MoneyField("total articles")
    delivery_fee = MoneyField("frais de livraison")
    delivery_fee_waived = models.BooleanField("livraison offerte", default=False)
    discount_amount = MoneyField("remise")
    discount_reason = models.ForeignKey(
        "settings_app.Reason",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="motif de remise",
    )
    discount_note = models.CharField("précision remise", max_length=200, blank=True)
    discount_approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="remise validée par",
    )
    total = MoneyField("total à payer")

    # --- Paiement (cycle distinct, CDC §5.3 ; encaissements dans payments.Payment)
    payment_method = models.CharField(
        "moyen de paiement", max_length=14, choices=PaymentMethod.choices, blank=True
    )
    payment_status = models.CharField(
        "statut du paiement",
        max_length=10,
        choices=PaymentStatus.choices,
        default=PaymentStatus.A_PAYER,
        db_index=True,
    )
    payment_waiver_reason = models.ForeignKey(
        "settings_app.Reason",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="motif « livrée sans encaissement »",
        help_text="EF-27",
    )

    # --- Plateformes (EF-06, RG-15)
    platform_reference = models.CharField("référence plateforme", max_length=60, blank=True)
    platform_time = models.DateTimeField("heure plateforme (t_plateforme)", null=True, blank=True)

    # --- Délai annoncé (EF-08, RG-05, HYPOTHESE Q-20) : sert à KPI-11
    estimated_minutes = models.PositiveSmallIntegerField(
        "délai annoncé (min)", null=True, blank=True
    )

    note = models.TextField("note", blank=True)

    # --- Mode dégradé (EF-57, T-60)
    is_reentered = models.BooleanField("ressaisie", default=False)
    declared_at = models.DateTimeField("heure réelle déclarée", null=True, blank=True)
    outage = models.ForeignKey(
        "continuity.Outage",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="orders",
        verbose_name="panne",
    )

    # --- Auteurs et poste
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name="saisie par",
    )
    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="validée par",
    )
    workstation = models.ForeignKey(
        "accounts.Workstation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="poste de saisie",
    )

    # --- Horodatages du CDC §5.2 (jamais modifiés une fois écrits : trigger PostgreSQL)
    opened_at = models.DateTimeField("ouverture de la saisie (t_saisie)")
    validated_at = models.DateTimeField(
        "validation (t_validation)", null=True, blank=True, db_index=True
    )
    prep_started_at = models.DateTimeField("début de préparation (t_debut)", null=True, blank=True)
    ready_at = models.DateTimeField("fin de préparation (t_fin)", null=True, blank=True)
    departed_at = models.DateTimeField("1er départ (t_depart)", null=True, blank=True)
    delivered_at = models.DateTimeField("livraison (t_livraison)", null=True, blank=True)
    cancelled_at = models.DateTimeField("annulation (t_annulation)", null=True, blank=True)

    # --- Annulation (RG-08)
    cancellation_reason = models.ForeignKey(
        "settings_app.Reason",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="motif d'annulation",
    )
    cancellation_note = models.CharField("précision annulation", max_length=200, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="annulée par",
    )

    objects = OrderQuerySet.as_manager()

    # Colonnes protégées par le trigger orders_order_immutable_timestamps (migration 0002).
    IMMUTABLE_TIMESTAMPS = (
        "opened_at",
        "validated_at",
        "prep_started_at",
        "ready_at",
        "departed_at",
        "delivered_at",
        "cancelled_at",
    )

    class Meta:
        verbose_name = "commande"
        verbose_name_plural = "commandes"
        ordering = ["-service_date", "-daily_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["service_date", "daily_number"], name="uniq_order_daily_number"
            ),
            # RG-15 / EF-06 : une référence plateforme ne sert qu'une fois par canal.
            models.UniqueConstraint(
                fields=["channel", "platform_reference"],
                condition=~Q(platform_reference=""),
                name="uniq_order_platform_reference",
                violation_error_message="Cette référence plateforme a déjà été saisie.",
            ),
            models.CheckConstraint(
                condition=Q(discount_amount__lte=F("items_total") + F("delivery_fee")),
                name="order_discount_not_above_amount",
            ),
            models.CheckConstraint(
                condition=Q(total=F("items_total") + F("delivery_fee") - F("discount_amount")),
                name="order_total_consistent",
            ),
            models.CheckConstraint(
                condition=Q(is_reentered=False) | Q(declared_at__isnull=False),
                name="order_reentered_has_declared_time",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "validated_at"], name="order_status_validated_idx")
        ]

    def __str__(self) -> str:
        return f"#{self.short_number}"

    @property
    def short_number(self) -> str:
        """Numéro court du jour pour la cuisine : 001, 002… (RG-09, HYPOTHESE Q-27)."""
        return f"{self.daily_number:03d}"

    @property
    def status_display(self) -> str:
        return STATUS_DISPLAY[OrderStatus(self.status)]

    @property
    def is_final(self) -> bool:
        return self.status in FINAL_STATUSES

    @property
    def kpi_at(self):
        """Heure de référence des KPI : heure déclarée si ressaisie, sinon t_validation (CDC §6.1)."""
        return self.declared_at if self.is_reentered else self.validated_at


class OrderLine(TimeStampedModel):
    """Ligne de commande détaillée (base du calcul de consommation du lot 2, RG-10)."""

    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="lines", verbose_name="commande"
    )
    product = models.ForeignKey(
        "catalog.Product",
        on_delete=models.PROTECT,
        related_name="order_lines",
        verbose_name="produit",
    )
    product_name = models.CharField("produit (snapshot)", max_length=80)
    quantity = models.PositiveSmallIntegerField("quantité", default=1)
    unit_price = MoneyField("prix unitaire du canal")
    options_unit_total = MoneyField("suppléments par unité")
    line_total = MoneyField("total de la ligne")
    note = models.CharField("note", max_length=200, blank=True)
    position = models.PositiveSmallIntegerField("ordre", default=0)

    class Meta:
        verbose_name = "ligne de commande"
        verbose_name_plural = "lignes de commande"
        ordering = ["order", "position", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1), name="orderline_quantity_positive"
            ),
            models.CheckConstraint(
                condition=Q(line_total=F("quantity") * (F("unit_price") + F("options_unit_total"))),
                name="orderline_total_consistent",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.quantity} × {self.product_name}"


class OrderLineOption(models.Model):
    """Option choisie sur une ligne (snapshot du nom et du supplément)."""

    line = models.ForeignKey(
        OrderLine, on_delete=models.CASCADE, related_name="options", verbose_name="ligne"
    )
    option = models.ForeignKey(
        "catalog.Option", on_delete=models.PROTECT, related_name="+", verbose_name="option"
    )
    group_name = models.CharField("groupe (snapshot)", max_length=60)
    option_name = models.CharField("option (snapshot)", max_length=60)
    price_delta = MoneyField("supplément")

    class Meta:
        verbose_name = "option choisie"
        verbose_name_plural = "options choisies"
        constraints = [models.UniqueConstraint(fields=["line", "option"], name="uniq_line_option")]

    def __str__(self) -> str:
        return self.option_name


class AppendOnlyQuerySet(models.QuerySet):
    """Interdit update() et delete() en masse (doublé par un trigger PostgreSQL)."""

    def update(self, **kwargs):
        raise PermissionError("Historique non modifiable.")

    def delete(self):
        raise PermissionError("Historique non supprimable.")


class OrderStatusEvent(models.Model):
    """Historique des changements de statut : heure, auteur, poste (EF-39). Append-only."""

    order = models.ForeignKey(
        Order, on_delete=models.PROTECT, related_name="events", verbose_name="commande"
    )
    from_status = models.CharField("de", max_length=16, choices=OrderStatus.choices, blank=True)
    to_status = models.CharField("vers", max_length=16, choices=OrderStatus.choices)
    at = models.DateTimeField("heure", db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        related_name="+",
        verbose_name="auteur",
    )
    workstation = models.ForeignKey(
        "accounts.Workstation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="poste",
    )
    reason = models.ForeignKey(
        "settings_app.Reason",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="motif",
    )
    note = models.CharField("note", max_length=200, blank=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        verbose_name = "changement de statut"
        verbose_name_plural = "historique des statuts"
        ordering = ["order", "at", "id"]

    def __str__(self) -> str:
        return f"{self.order} : {self.from_status or '—'} → {self.to_status}"

    def save(self, *args, **kwargs) -> None:
        if self.pk is not None:
            raise PermissionError("Historique non modifiable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Historique non supprimable.")


class DailyCounter(models.Model):
    """Compteur du numéro court par jour de service, verrouillé par select_for_update (RG-09)."""

    service_date = models.DateField("jour de service", primary_key=True)
    last_number = models.PositiveSmallIntegerField("dernier numéro", default=0)

    class Meta:
        verbose_name = "compteur du jour"
        verbose_name_plural = "compteurs du jour"

    def __str__(self) -> str:
        return f"{self.service_date} : {self.last_number}"
