"""Paramètres métier modifiables par le gérant, sans développeur (EF-56, T-05)."""

from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import MoneyField, TimeStampedModel


class PriceList(models.TextChoices):
    """Grilles de prix d'un produit (EF-15, RG-04). Chaque canal utilise une grille."""

    DIRECT = "DIRECT", "Prix direct"
    YANGO_FOOD = "YANGO_FOOD", "Prix Yango Food"
    GLOVO = "GLOVO", "Prix Glovo"


class DeliveryMode(models.TextChoices):
    """Mode de livraison (EF-21, RG-06)."""

    INTERNE = "INTERNE", "Livreur interne"
    COURSIER_YANGO = "COURSIER_YANGO", "Coursier Yango"
    COURSIER_PLATEFORME = "COURSIER_PLATEFORME", "Coursier de la plateforme"


class Channel(TimeStampedModel):
    """Canal de commande (RG-01) : une donnée paramétrable, pas du code (ENF-20).

    Codes du lot 1 : TELEPHONE, WHATSAPP, YANGO_FOOD, GLOVO, COMPTOIR.
    """

    code = models.SlugField("code", max_length=30, unique=True)
    label = models.CharField("libellé", max_length=60)
    price_list = models.CharField(
        "grille de prix", max_length=12, choices=PriceList.choices, default=PriceList.DIRECT
    )
    is_platform = models.BooleanField(
        "plateforme",
        default=False,
        help_text="Yango Food, Glovo : référence et heure plateforme obligatoires (EF-06).",
    )
    is_counter = models.BooleanField(
        "comptoir", default=False, help_text="Vente sur place : ni adresse ni livreur (EF-02)."
    )
    default_delivery_mode = models.CharField(
        "mode de livraison par défaut",
        max_length=20,
        choices=DeliveryMode.choices,
        blank=True,
        help_text="RG-06 : pour les plateformes, coursier de la plateforme ou livreur interne selon le contrat.",
    )
    color_key = models.SlugField(
        "clé de couleur", max_length=20, blank=True, help_text="Classe CSS badge-ch-<clé> (charte)."
    )
    sort_order = models.PositiveSmallIntegerField("ordre", default=0)
    is_active = models.BooleanField("actif", default=True)

    class Meta:
        verbose_name = "canal"
        verbose_name_plural = "canaux"
        ordering = ["sort_order", "label"]

    def __str__(self) -> str:
        return self.label


class DeliveryZone(TimeStampedModel):
    """Zone de livraison (RG-02) : frais fixes et temps de trajet (RG-05)."""

    code = models.SlugField("code", max_length=30, unique=True)
    name = models.CharField("nom", max_length=60)
    fee = MoneyField("frais de livraison (F CFA)")
    travel_minutes = models.PositiveSmallIntegerField("trajet (min)", default=20)
    served_internally = models.BooleanField(
        "desservie par les livreurs internes", default=True, help_text="RG-06"
    )
    is_out_of_zone = models.BooleanField(
        "hors zone", default=False, help_text="Sur devis ou coursier Yango (RG-02)."
    )
    sort_order = models.PositiveSmallIntegerField("ordre", default=0)
    is_active = models.BooleanField("active", default=True)

    class Meta:
        verbose_name = "zone de livraison"
        verbose_name_plural = "zones de livraison"
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name


class Neighborhood(TimeStampedModel):
    """Quartier d'Abidjan rattaché à une zone (RG-02 : une zone = une liste de quartiers)."""

    name = models.CharField("quartier", max_length=80, unique=True)
    zone = models.ForeignKey(
        DeliveryZone, on_delete=models.PROTECT, related_name="neighborhoods", verbose_name="zone"
    )

    class Meta:
        verbose_name = "quartier"
        verbose_name_plural = "quartiers"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Reason(TimeStampedModel):
    """Motifs paramétrables : remise, annulation, échec de livraison, exception de paiement."""

    class Kind(models.TextChoices):
        DISCOUNT = "DISCOUNT", "Remise"
        CANCELLATION = "CANCELLATION", "Annulation"
        DELIVERY_FAILURE = "DELIVERY_FAILURE", "Échec de livraison"
        PAYMENT_WAIVER = "PAYMENT_WAIVER", "Livrée sans encaissement"

    kind = models.CharField("type", max_length=20, choices=Kind.choices, db_index=True)
    code = models.SlugField("code", max_length=40)
    label = models.CharField("libellé", max_length=80)
    requires_note = models.BooleanField(
        "précision obligatoire", default=False, help_text="Ex. « Autre »."
    )
    sort_order = models.PositiveSmallIntegerField("ordre", default=0)
    is_active = models.BooleanField("actif", default=True)

    class Meta:
        verbose_name = "motif"
        verbose_name_plural = "motifs"
        ordering = ["kind", "sort_order", "label"]
        constraints = [
            models.UniqueConstraint(fields=["kind", "code"], name="uniq_reason_kind_code")
        ]

    def __str__(self) -> str:
        return self.label


class OpeningHours(TimeStampedModel):
    """Horaires d'ouverture (RG-13, CDC Q-01)."""

    class Weekday(models.IntegerChoices):
        LUNDI = 0, "Lundi"
        MARDI = 1, "Mardi"
        MERCREDI = 2, "Mercredi"
        JEUDI = 3, "Jeudi"
        VENDREDI = 4, "Vendredi"
        SAMEDI = 5, "Samedi"
        DIMANCHE = 6, "Dimanche"

    weekday = models.PositiveSmallIntegerField("jour", choices=Weekday.choices, unique=True)
    is_open = models.BooleanField("ouvert", default=True)
    opens_at = models.TimeField("ouverture", null=True, blank=True)
    closes_at = models.TimeField("fermeture", null=True, blank=True)

    class Meta:
        verbose_name = "horaire"
        verbose_name_plural = "horaires"
        ordering = ["weekday"]

    def __str__(self) -> str:
        if not self.is_open:
            return f"{self.get_weekday_display()} : fermé"
        return f"{self.get_weekday_display()} : {self.opens_at:%H:%M}-{self.closes_at:%H:%M}"

    def clean(self) -> None:
        if self.is_open and (not self.opens_at or not self.closes_at):
            raise ValidationError("Indiquez l'heure d'ouverture et de fermeture.")
        if self.is_open and self.opens_at and self.closes_at and self.opens_at >= self.closes_at:
            raise ValidationError("L'heure de fermeture doit suivre l'heure d'ouverture.")


class MessageTemplate(TimeStampedModel):
    """Messages types préremplis (WhatsApp, EF-34). Variables : {client}, {numero}, {total}, {lien}…"""

    code = models.SlugField("code", max_length=30, unique=True)
    title = models.CharField("titre", max_length=80)
    body = models.TextField("texte")
    is_active = models.BooleanField("actif", default=True)

    class Meta:
        verbose_name = "message type"
        verbose_name_plural = "messages types"
        ordering = ["title"]

    def __str__(self) -> str:
        return self.title


class BusinessSettings(TimeStampedModel):
    """Paramètres généraux : une seule ligne (singleton), lue par BusinessSettings.load()."""

    # Livraison et délais (RG-03, RG-05, EF-19)
    free_delivery_threshold = models.PositiveIntegerField(
        "livraison offerte dès (F CFA)",
        null=True,
        blank=True,
        help_text="Vide = règle désactivée (RG-03).",
    )
    standard_prep_minutes = models.PositiveSmallIntegerField(
        "préparation standard (min)", default=15
    )
    minutes_per_queued_order = models.PositiveSmallIntegerField(
        "attente par commande en file (min)", default=2, help_text="RG-05 (HYPOTHESE Q-20)."
    )
    kitchen_alert_minutes = models.PositiveSmallIntegerField(
        "alerte cuisine après (min)", default=10
    )
    kitchen_ticket_enabled = models.BooleanField(
        "ticket de production imprimable",
        default=False,
        help_text="EF-37 (Could) : bouton « Imprimer » en cuisine.",
    )

    # Remises (RG-14, HYPOTHESE Q-24)
    discount_approval_threshold = models.PositiveIntegerField(
        "validation gérant au-delà de (F CFA)",
        default=0,
        help_text="0 = toute remise exige le gérant.",
    )

    # Espèces (RG-07)
    cash_cap_per_order = models.PositiveIntegerField(
        "plafond espèces par commande (F CFA)", default=30000
    )
    courier_cash_cap = models.PositiveIntegerField(
        "plafond espèces en poche par livreur (F CFA)", default=50000
    )
    mobile_payment_required_for_new_customers = models.BooleanField(
        "paiement mobile exigé pour un nouveau client", default=False
    )

    # Sessions (ENF-08) : déconnexion automatique après inactivité
    session_idle_minutes_staff = models.PositiveSmallIntegerField(
        "déconnexion après inactivité · équipe (min)",
        default=720,
        help_text="Opérateur, cuisine, livreur.",
    )
    session_idle_minutes_manager = models.PositiveSmallIntegerField(
        "déconnexion après inactivité · gérant (min)", default=30
    )

    # Justificatif (EF-32, RG-09, Q-12)
    company_name = models.CharField("nom commercial", max_length=80, default="Tasty Roasty")
    legal_name = models.CharField("raison sociale", max_length=120, default="LA RÔTISSERIE SARL")
    address = models.CharField("adresse", max_length=200, blank=True)
    phone = models.CharField("téléphone", max_length=30, blank=True)
    rccm = models.CharField("RCCM", max_length=40, blank=True)
    ncc = models.CharField("NCC", max_length=40, blank=True)
    receipt_footer = models.TextField(
        "mentions du justificatif",
        blank=True,
        default="Ce justificatif n'est pas un reçu fiscal. Données traitées conformément à la loi n° 2013-450.",
    )
    receipt_link_days = models.PositiveSmallIntegerField(
        "validité du lien du justificatif (jours)", default=90, help_text="HYPOTHESE Q-12"
    )

    class Meta:
        verbose_name = "paramètres généraux"
        verbose_name_plural = "paramètres généraux"

    def __str__(self) -> str:
        return "Paramètres généraux"

    def save(self, *args, **kwargs) -> None:
        # Singleton : une seule ligne (pk=1). Une 2e instance ne doit jamais écraser la 1re.
        if self._state.adding and type(self).objects.filter(pk=1).exists():
            raise ValueError(
                "Les paramètres généraux existent déjà : utilisez BusinessSettings.load()."
            )
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls) -> "BusinessSettings":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
