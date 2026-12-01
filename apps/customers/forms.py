"""Formulaires des clients (T-13, T-14)."""

from typing import Any

from django import forms

from apps.core.utils import normalize_phone
from apps.settings_app.models import DeliveryZone, Neighborhood

from .models import Address, Customer

PHONE_ATTRS = {
    "class": "form-control form-control-lg tabular",
    "inputmode": "numeric",
    "autocomplete": "off",
    "maxlength": "14",
    "placeholder": "07 07 12 34 56",
}


class PhoneField(forms.CharField):
    def clean(self, value: Any) -> str:
        number = normalize_phone(super().clean(value) or "")
        if len(number) != 10:
            raise forms.ValidationError("Le numéro doit comporter 10 chiffres.")
        return number


class QuickCustomerForm(forms.Form):
    """Création rapide : nom + quartier (EF-03). Zone demandée seulement si le quartier est inconnu."""

    phone = PhoneField(label="Téléphone", widget=forms.TextInput(attrs=PHONE_ATTRS))
    name = forms.CharField(
        label="Nom",
        max_length=120,
        widget=forms.TextInput(attrs={"class": "form-control form-control-lg", "autofocus": True}),
    )
    neighborhood = forms.CharField(
        label="Quartier",
        max_length=80,
        widget=forms.TextInput(
            attrs={
                "class": "form-control form-control-lg",
                "list": "quartiers",
                "autocomplete": "off",
            }
        ),
    )
    zone = forms.ModelChoiceField(
        label="Zone de livraison",
        queryset=DeliveryZone.objects.filter(is_active=True),
        required=False,
        empty_label="— si le quartier n'est pas dans la liste —",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    landmark = forms.CharField(
        label="Point de repère",
        max_length=200,
        required=False,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "Face à la pharmacie, portail vert…"}
        ),
    )


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ("name", "notes")
        labels = {"name": "Nom", "notes": "Notes (préférences, accès…)"}
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }


class PhoneForm(forms.Form):
    number = PhoneField(
        label="Nouveau numéro",
        widget=forms.TextInput(attrs={**PHONE_ATTRS, "class": "form-control tabular"}),
    )


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = ("label", "neighborhood", "zone", "details", "landmark", "is_default")
        labels = {
            "label": "Libellé",
            "details": "Adresse / quartier (si absent de la liste)",
            "is_default": "Adresse par défaut",
        }
        widgets = {
            "label": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Domicile, Bureau…"}
            ),
            "neighborhood": forms.Select(attrs={"class": "form-select"}),
            "zone": forms.Select(attrs={"class": "form-select"}),
            "details": forms.TextInput(attrs={"class": "form-control"}),
            "landmark": forms.TextInput(attrs={"class": "form-control"}),
            "is_default": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        neighborhood = self.fields["neighborhood"]
        zone = self.fields["zone"]
        assert isinstance(neighborhood, forms.ModelChoiceField)
        assert isinstance(zone, forms.ModelChoiceField)
        neighborhood.queryset = Neighborhood.objects.select_related("zone").order_by("name")
        zone.queryset = DeliveryZone.objects.filter(is_active=True)
        self.fields["zone"].help_text = "Déduite du quartier quand il est dans la liste."

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        if not data.get("neighborhood") and not data.get("zone"):
            raise forms.ValidationError(
                "Choisissez un quartier de la liste, ou à défaut la zone de livraison."
            )
        return data
