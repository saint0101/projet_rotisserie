"""Formulaires : connexion (PIN, mot de passe, 2FA), PIN personnel, comptes, poste."""

from typing import Any

from django import forms

from .models import PIN_LENGTH, Role, User, Workstation
from .services import PinError, validate_new_pin

PIN_WIDGET = forms.PasswordInput(
    attrs={
        "class": "form-control form-control-lg text-center tabular",
        "inputmode": "numeric",
        "autocomplete": "off",
        "pattern": r"\d*",
        "maxlength": str(PIN_LENGTH),
        "autofocus": True,
    }
)


class PinLoginForm(forms.Form):
    pin = forms.CharField(
        label="Code", min_length=PIN_LENGTH, max_length=PIN_LENGTH, widget=PIN_WIDGET
    )


class ManagerLoginForm(forms.Form):
    username = forms.CharField(
        label="Identifiant",
        widget=forms.TextInput(
            attrs={
                "class": "form-control form-control-lg",
                "autocomplete": "username",
                "autocapitalize": "none",
                "autofocus": True,
            }
        ),
    )
    password = forms.CharField(
        label="Mot de passe",
        strip=False,
        widget=forms.PasswordInput(
            attrs={"class": "form-control form-control-lg", "autocomplete": "current-password"}
        ),
    )


class OtpForm(forms.Form):
    token = forms.RegexField(
        label="Code de vérification",
        regex=r"^\d{6}$",
        error_messages={"invalid": "Saisissez les 6 chiffres affichés par l'application."},
        widget=forms.TextInput(
            attrs={
                "class": "form-control form-control-lg text-center tabular fs-2",
                "inputmode": "numeric",
                "autocomplete": "one-time-code",
                "maxlength": "6",
                "autofocus": True,
            }
        ),
    )


class NewPinForm(forms.Form):
    pin = forms.CharField(label="Nouveau code", widget=PIN_WIDGET)
    pin_confirm = forms.CharField(
        label="Confirmez le code",
        widget=forms.PasswordInput(attrs={**PIN_WIDGET.attrs, "autofocus": False}),
    )

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        pin, confirm = data.get("pin", ""), data.get("pin_confirm", "")
        if pin and confirm and pin != confirm:
            raise forms.ValidationError("Les deux codes ne sont pas identiques.")
        try:
            validate_new_pin(pin)
        except PinError as exc:
            raise forms.ValidationError(str(exc)) from exc
        return data


class UserForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "role", "phone", "color")
        labels = {
            "first_name": "Prénom",
            "last_name": "Nom",
            "phone": "Téléphone",
            "color": "Couleur",
        }
        widgets = {
            "first_name": forms.TextInput(attrs={"class": "form-control", "autofocus": True}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "role": forms.RadioSelect(attrs={"class": "btn-check"}),
            "phone": forms.TextInput(
                attrs={"class": "form-control", "inputmode": "numeric", "maxlength": "10"}
            ),
            "color": forms.TextInput(
                attrs={"class": "form-control form-control-color", "type": "color"}
            ),
        }

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        role_field = self.fields["role"]
        assert isinstance(role_field, forms.ChoiceField)
        role_field.choices = Role.choices


class WorkstationForm(forms.Form):
    workstation = forms.ModelChoiceField(
        label="Ce terminal est le poste",
        queryset=Workstation.objects.filter(is_active=True),
        empty_label=None,
        widget=forms.Select(attrs={"class": "form-select form-select-lg"}),
    )
