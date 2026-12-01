"""Écran Paramètres du gérant (T-05) : zones et frais, seuils et plafonds, horaires, messages."""

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from apps.accounts.permissions import permission_required

from . import services
from .forms import BusinessSettingsForm, MessageTemplateFormSet, OpeningHoursFormSet, ZoneFormSet
from .models import BusinessSettings, DeliveryZone, MessageTemplate, OpeningHours


@permission_required("settings.manage")
def edit(request: HttpRequest) -> HttpResponse:
    data = request.POST or None
    general = BusinessSettingsForm(data, instance=BusinessSettings.load(), prefix="g")
    zones = ZoneFormSet(
        data, queryset=DeliveryZone.objects.order_by("sort_order", "name"), prefix="z"
    )
    hours = OpeningHoursFormSet(data, queryset=OpeningHours.objects.all(), prefix="h")
    message_templates = MessageTemplateFormSet(
        data, queryset=MessageTemplate.objects.all(), prefix="m"
    )

    if request.method == "POST":
        if all(f.is_valid() for f in (general, zones, hours, message_templates)):
            warnings = services.save_settings(
                request.user,
                general=general,
                zones=zones,
                hours=hours,
                message_templates=message_templates,
                request=request,
            )
            for warning in warnings:
                messages.warning(request, warning)
            messages.success(
                request, "Paramètres enregistrés. Ils s'appliquent aux nouvelles commandes."
            )
            return redirect("settings_app:edit")
        messages.error(request, "Certains champs sont à corriger (voir en rouge).")

    return render(
        request,
        "settings_app/edit.html",
        {
            "general": general,
            "zones": zones,
            "hours": hours,
            "message_templates": message_templates,
            "prep_minutes": BusinessSettings.load().standard_prep_minutes,
            "nav_active": "parametres",
        },
    )
