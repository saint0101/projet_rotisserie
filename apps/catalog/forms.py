"""Formulaires du catalogue (T-09 à T-11)."""

from typing import Any

from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory

from apps.settings_app.models import PriceList

from .models import Category, Option, OptionGroup, Product

MONEY = {"class": "form-control tabular", "inputmode": "numeric", "min": 0, "step": 50}
PHOTO_MAX_BYTES = 8 * 1024 * 1024


class ProductForm(forms.ModelForm):
    price_direct = forms.IntegerField(
        label="Direct",
        min_value=0,
        widget=forms.NumberInput(attrs=MONEY),
        help_text="Téléphone, WhatsApp et comptoir.",
    )
    price_yango = forms.IntegerField(
        label="Yango Food", min_value=0, required=False, widget=forms.NumberInput(attrs=MONEY)
    )
    price_glovo = forms.IntegerField(
        label="Glovo", min_value=0, required=False, widget=forms.NumberInput(attrs=MONEY)
    )
    # Hors champs du modèle : le service optimise l'image avant de l'enregistrer.
    new_photo = forms.ImageField(
        label="Photo",
        required=False,
        widget=forms.FileInput(attrs={"class": "form-control", "accept": "image/*"}),
    )
    remove_photo = forms.BooleanField(
        label="Retirer la photo",
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    PRICE_FIELDS = {
        "price_direct": PriceList.DIRECT,
        "price_yango": PriceList.YANGO_FOOD,
        "price_glovo": PriceList.GLOVO,
    }

    class Meta:
        model = Product
        fields = (
            "name",
            "short_name",
            "category",
            "description",
            "photo",
            "option_groups",
            "needs_preparation",
            "is_available",
            "is_active",
            "sort_order",
        )
        labels = {
            "name": "Nom sur le justificatif",
            "short_name": "Nom court (cuisine)",
            "is_available": "Disponible aujourd'hui",
            "is_active": "Visible à la vente",
            "option_groups": "Options proposées à la saisie",
        }
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "autofocus": True}),
            "short_name": forms.TextInput(attrs={"class": "form-control", "maxlength": 18}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "option_groups": forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
            "needs_preparation": forms.CheckboxInput(
                attrs={"class": "form-check-input", "role": "switch"}
            ),
            "is_available": forms.CheckboxInput(
                attrs={"class": "form-check-input", "role": "switch"}
            ),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input", "role": "switch"}),
            "sort_order": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["short_name"].required = True
        self.fields["category"].queryset = Category.objects.filter(is_active=True)  # type: ignore[attr-defined]
        if self.instance.pk:
            prices = {p.price_list: p.amount for p in self.instance.prices.all()}
            for field, price_list in self.PRICE_FIELDS.items():
                self.fields[field].initial = prices.get(price_list)

    def clean_new_photo(self) -> Any:
        photo = self.cleaned_data.get("new_photo")
        if photo and getattr(photo, "size", 0) > PHOTO_MAX_BYTES:
            raise forms.ValidationError("Photo trop lourde (8 Mo maximum).")
        return photo

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        direct = data.get("price_direct")
        for field in ("price_yango", "price_glovo"):
            value = data.get(field)
            if value is not None and direct is not None and value < direct:
                self.add_error(
                    field, "Le prix plateforme ne peut pas être inférieur au prix direct (RG-04)."
                )
        return data

    def prices(self) -> dict[str, int | None]:
        return {
            price_list: self.cleaned_data.get(field)
            for field, price_list in self.PRICE_FIELDS.items()
        }


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ("name", "icon", "sort_order", "is_active")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "icon": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "flame, utensils, package…"}
            ),
            "sort_order": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class OptionGroupForm(forms.ModelForm):
    class Meta:
        model = OptionGroup
        fields = ("name", "is_required", "max_choices", "sort_order")
        labels = {"max_choices": "Nombre de choix maximum"}
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Accompagnement, Sauce, Taille…"}
            ),
            "is_required": forms.CheckboxInput(
                attrs={"class": "form-check-input", "role": "switch"}
            ),
            "max_choices": forms.NumberInput(
                attrs={"class": "form-control", "min": 1, "style": "max-width: 6rem"}
            ),
            "sort_order": forms.NumberInput(
                attrs={"class": "form-control", "min": 0, "style": "max-width: 6rem"}
            ),
        }


OptionFormSet: type[BaseInlineFormSet] = inlineformset_factory(
    OptionGroup,
    Option,
    fields=("name", "price_delta", "is_default", "is_available", "sort_order"),
    extra=2,
    can_delete=True,
    widgets={
        "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Attiéké"}),
        "price_delta": forms.NumberInput(attrs={**MONEY, "style": "width: 7rem"}),
        "is_default": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        "is_available": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        "sort_order": forms.NumberInput(
            attrs={"class": "form-control", "min": 0, "style": "width: 5rem"}
        ),
    },
)
