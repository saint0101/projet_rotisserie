"""Enregistrement des paramètres métier, tracé dans le journal d'audit (EF-56, T-05, T-06).

Un paramètre modifié s'applique aux nouvelles commandes : les commandes déjà saisies
gardent leurs montants (ils sont recopiés dans la commande).
"""

from typing import Any

from django.db import transaction
from django.forms import BaseModelFormSet, ModelForm
from django.http import HttpRequest
from django.utils.text import slugify

from apps.audit.models import AuditAction
from apps.audit.services import changes, json_value, record, snapshot
from apps.customers.models import Address

from .models import DeliveryZone, Neighborhood


def _audit_form(
    actor: Any, form: ModelForm, request: HttpRequest | None, created: bool = False
) -> None:
    fields = list(form.Meta.fields)  # type: ignore[attr-defined]
    after = snapshot(form.instance, fields)
    if created:
        record(
            actor,
            AuditAction.SETTINGS_CHANGE,
            form.instance,
            after=after,
            reason="Création",
            request=request,
        )
        return
    before = {name: json_value(form.initial.get(name)) for name in fields}
    old, new = changes(before, after)
    if new:
        record(
            actor,
            AuditAction.SETTINGS_CHANGE,
            form.instance,
            before=old,
            after=new,
            request=request,
        )


def _sync_neighborhoods(zone: DeliveryZone, names: list[str]) -> list[str]:
    """Aligne les quartiers d'une zone sur la liste saisie. Renvoie les avertissements."""
    warnings = []
    for name in names:
        neighborhood, created = Neighborhood.objects.get_or_create(
            name=name, defaults={"zone": zone}
        )
        if not created and neighborhood.zone_id != zone.pk:
            neighborhood.zone = zone  # un quartier n'appartient qu'à une zone : il change de zone
            neighborhood.save(update_fields=["zone", "updated_at"])
    for neighborhood in zone.neighborhoods.exclude(name__in=names):
        if Address.objects.filter(neighborhood=neighborhood).exists():
            warnings.append(
                f"« {neighborhood.name} » est utilisé par des adresses clients : conservé."
            )
        else:
            neighborhood.delete()
    return warnings


@transaction.atomic
def save_settings(
    actor: Any,
    *,
    general: ModelForm,
    zones: BaseModelFormSet,
    hours: BaseModelFormSet,
    message_templates: BaseModelFormSet,
    request: HttpRequest | None = None,
) -> list[str]:
    warnings: list[str] = []
    if general.has_changed():
        general.save()
        _audit_form(actor, general, request)

    for form in zones.forms:
        if not form.has_changed():
            continue
        created = form.instance.pk is None
        if created and not form.cleaned_data.get("name"):
            continue  # ligne vide « nouvelle zone »
        zone = form.save(commit=False)
        if created:
            zone.code = _unique_zone_code(zone.name)
        zone.save()
        if {"name", "fee", "travel_minutes", "served_internally", "is_active"} & set(
            form.changed_data
        ) or created:
            _audit_form(actor, form, request, created=created)
        if "neighborhoods" in form.changed_data or created:
            warnings += _sync_neighborhoods(zone, form.neighborhood_names())

    for formset in (hours, message_templates):
        for form in formset.forms:
            if form.has_changed():
                form.save()
                _audit_form(actor, form, request)
    return warnings


def _unique_zone_code(name: str) -> str:
    base = slugify(name)[:25] or "zone"
    code, n = base, 1
    while DeliveryZone.objects.filter(code=code).exists():
        n += 1
        code = f"{base}-{n}"
    return code
