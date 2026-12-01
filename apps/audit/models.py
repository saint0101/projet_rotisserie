"""Journal d'audit immuable : prix, remises, annulations, paiements… (EF-55, ENF-15, T-06).

Append-only à deux niveaux : l'ORM refuse update/delete, et un trigger PostgreSQL
(migration 0002) refuse UPDATE et DELETE en base. Conservation : 1 an (purge planifiée,
seule exception autorisée, en phase 6).
"""

from django.conf import settings
from django.db import models


class AuditAction(models.TextChoices):
    PRICE_CHANGE = "PRICE_CHANGE", "Modification de prix"
    PRODUCT_AVAILABILITY = "PRODUCT_AVAILABILITY", "Produit épuisé / disponible"
    CATALOG_CHANGE = "CATALOG_CHANGE", "Modification du catalogue"
    CUSTOMER_CHANGE = "CUSTOMER_CHANGE", "Fiche client / consentement"
    DISCOUNT = "DISCOUNT", "Remise"
    ORDER_UPDATE = "ORDER_UPDATE", "Modification de commande"
    CANCELLATION = "CANCELLATION", "Annulation"
    PAYMENT = "PAYMENT", "Paiement"
    REFUND = "REFUND", "Remboursement"
    CASH_CLOSING = "CASH_CLOSING", "Caisse livreur (dépôt, clôture)"
    RECEIPT = "RECEIPT", "Justificatif / RNE-FNE"
    SETTINGS_CHANGE = "SETTINGS_CHANGE", "Modification des paramètres"
    USER_CHANGE = "USER_CHANGE", "Modification d'un utilisateur"
    LOGIN_LOCKOUT = "LOGIN_LOCKOUT", "Verrouillage de compte"
    EXPORT = "EXPORT", "Export de données"


class AuditLogQuerySet(models.QuerySet["AuditLog"]):
    def update(self, **kwargs):
        raise PermissionError("Le journal d'audit n'est pas modifiable.")

    def delete(self):
        raise PermissionError("Le journal d'audit n'est pas supprimable.")


class AuditLog(models.Model):
    at = models.DateTimeField("date", auto_now_add=True, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="auteur",
    )
    action = models.CharField("action", max_length=24, choices=AuditAction.choices, db_index=True)
    target_type = models.CharField("objet", max_length=60, help_text="app.Modèle")
    target_id = models.CharField("identifiant", max_length=64, db_index=True)
    target_repr = models.CharField("libellé", max_length=200)
    before = models.JSONField("avant", null=True, blank=True)
    after = models.JSONField("après", null=True, blank=True)
    reason = models.CharField("motif", max_length=200, blank=True)
    ip_address = models.GenericIPAddressField("adresse IP", null=True, blank=True)
    workstation = models.CharField("poste", max_length=60, blank=True)

    objects = AuditLogQuerySet.as_manager()

    class Meta:
        verbose_name = "entrée du journal d'audit"
        verbose_name_plural = "journal d'audit"
        ordering = ["-at", "-id"]
        indexes = [models.Index(fields=["target_type", "target_id"], name="audit_target_idx")]

    def __str__(self) -> str:
        return f"{self.at:%d/%m/%Y %H:%M} · {self.get_action_display()} · {self.target_repr}"

    def save(self, *args, **kwargs) -> None:
        if self.pk is not None:
            raise PermissionError("Le journal d'audit n'est pas modifiable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Le journal d'audit n'est pas supprimable.")
