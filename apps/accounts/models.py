import datetime as dt

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel, ivorian_phone_validator

TEMPORARY_PIN_VALIDITY = dt.timedelta(hours=24)
PIN_LENGTH = 4  # HYPOTHESE Q-10 (maquette)


class Role(models.TextChoices):
    """Les 4 rôles du lot 1 (T-04). La matrice de droits est dans permissions.py (phase 2)."""

    GERANT = "GERANT", "Gérant"
    OPERATEUR = "OPERATEUR", "Opérateur"
    CUISINE = "CUISINE", "Cuisine"
    LIVREUR = "LIVREUR", "Livreur"


class User(AbstractUser):
    """Utilisateur nominatif (ENF-08). Connexion par PIN sur les postes partagés."""

    role = models.CharField("rôle", max_length=16, choices=Role.choices, db_index=True)
    phone = models.CharField(
        "téléphone", max_length=10, blank=True, validators=[ivorian_phone_validator]
    )
    pin_hash = models.CharField("PIN (haché)", max_length=128, blank=True, editable=False)
    pin_set_at = models.DateTimeField("PIN défini le", null=True, blank=True, editable=False)
    must_change_pin = models.BooleanField(
        "PIN provisoire",
        default=False,
        help_text="Le PIN donné par le gérant doit être changé à la 1re connexion.",
    )
    color = models.CharField("couleur de l'avatar", max_length=7, default="#842719")

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"
        ordering = ["first_name", "last_name"]

    def __str__(self) -> str:
        return self.get_full_name() or self.username

    # Le PIN n'est jamais stocké en clair (T-08) : même mécanisme de hachage que les mots de passe.
    def set_pin(self, raw_pin: str, *, temporary: bool = False) -> None:
        self.pin_hash = make_password(raw_pin)
        self.pin_set_at = timezone.now()
        self.must_change_pin = temporary

    @property
    def temporary_pin_expired(self) -> bool:
        """Un PIN provisoire est valable 24 h (maquette, écran Utilisateurs)."""
        if not self.must_change_pin or self.pin_set_at is None:
            return False
        return timezone.now() - self.pin_set_at > TEMPORARY_PIN_VALIDITY

    def check_pin(self, raw_pin: str) -> bool:
        return bool(self.pin_hash) and check_password(raw_pin, self.pin_hash)

    @property
    def has_pin(self) -> bool:
        return bool(self.pin_hash)

    @property
    def is_manager(self) -> bool:
        return self.role == Role.GERANT

    @property
    def initials(self) -> str:
        parts = [p for p in (self.first_name, self.last_name) if p]
        return "".join(p[0] for p in parts).upper() or self.username[:2].upper()


class Workstation(TimeStampedModel):
    """Poste de travail (« Caisse 1 », « Cuisine », « Mobile »…) enregistré avec chaque
    changement de statut (EF-39 : heure, auteur et poste)."""

    class Kind(models.TextChoices):
        CAISSE = "CAISSE", "Poste de commande"
        CUISINE = "CUISINE", "Cuisine"
        MOBILE = "MOBILE", "Mobile livreur"
        BUREAU = "BUREAU", "Bureau du gérant"

    name = models.CharField("nom", max_length=60, unique=True)
    kind = models.CharField("type", max_length=10, choices=Kind.choices)
    is_active = models.BooleanField("actif", default=True)

    class Meta:
        verbose_name = "poste de travail"
        verbose_name_plural = "postes de travail"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name
