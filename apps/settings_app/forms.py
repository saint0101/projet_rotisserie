"""Formulaires des paramètres métier (T-05)."""

from django import forms
from django.forms import modelformset_factory

from .models import BusinessSettings, DeliveryZone, MessageTemplate, OpeningHours

NUM = {"class": "form-control tabular", "inputmode": "numeric"}


class BusinessSettingsForm(forms.ModelForm):
    class Meta:
        model = BusinessSettings
        fields = (
            "free_delivery_threshold",
            "standard_prep_minutes",
            "minutes_per_queued_order",
            "kitchen_alert_minutes",
            "discount_approval_threshold",
            "cash_cap_per_order",
            "courier_cash_cap",
            "mobile_payment_required_for_new_customers",
            "kitchen_ticket_enabled",
            "session_idle_minutes_staff",
            "session_idle_minutes_manager",
            "company_name",
            "legal_name",
            "address",
            "phone",
            "rccm",
            "ncc",
            "receipt_footer",
            "receipt_link_days",
        )
        widgets = {
            **{
                f: forms.NumberInput(attrs={**NUM, "min": 0})
                for f in (
                    "free_delivery_threshold",
                    "standard_prep_minutes",
                    "minutes_per_queued_order",
                    "kitchen_alert_minutes",
                    "discount_approval_threshold",
                    "cash_cap_per_order",
                    "courier_cash_cap",
                    "session_idle_minutes_staff",
                    "session_idle_minutes_manager",
                    "receipt_link_days",
                )
            },
            "kitchen_ticket_enabled": forms.CheckboxInput(
                attrs={"class": "form-check-input", "role": "switch"}
            ),
            "mobile_payment_required_for_new_customers": forms.CheckboxInput(
                attrs={"class": "form-check-input", "role": "switch"}
            ),
            "receipt_footer": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            **{
                f: forms.TextInput(attrs={"class": "form-control"})
                for f in ("company_name", "legal_name", "address", "phone", "rccm", "ncc")
            },
        }

    def clean_session_idle_minutes_manager(self) -> int:
        value = self.cleaned_data["session_idle_minutes_manager"]
        if not 5 <= value <= 240:
            raise forms.ValidationError("Entre 5 et 240 minutes.")
        return value

    def clean_session_idle_minutes_staff(self) -> int:
        value = self.cleaned_data["session_idle_minutes_staff"]
        if not 5 <= value <= 960:
            raise forms.ValidationError("Entre 5 et 960 minutes (16 h).")
        return value


class ZoneForm(forms.ModelForm):
    neighborhoods = forms.CharField(
        label="Quartiers",
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control form-control-sm",
                "rows": 2,
                "placeholder": "Un quartier par ligne",
            }
        ),
    )

    class Meta:
        model = DeliveryZone
        fields = ("name", "fee", "travel_minutes", "served_internally", "is_active")
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Nom de la zone"}
            ),
            "fee": forms.NumberInput(
                attrs={**NUM, "min": 0, "step": 100, "style": "width: 7.5rem"}
            ),
            "travel_minutes": forms.NumberInput(attrs={**NUM, "min": 0, "style": "width: 4.5rem"}),
            "served_internally": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["neighborhoods"].initial = "\n".join(
                self.instance.neighborhoods.order_by("name").values_list("name", flat=True)
            )

    def neighborhood_names(self) -> list[str]:
        raw = self.cleaned_data.get("neighborhoods", "")
        return sorted({line.strip() for line in raw.splitlines() if line.strip()})


ZoneFormSet = modelformset_factory(DeliveryZone, form=ZoneForm, extra=1, can_delete=False)


class OpeningHoursForm(forms.ModelForm):
    class Meta:
        model = OpeningHours
        fields = ("is_open", "opens_at", "closes_at")
        widgets = {
            "is_open": forms.CheckboxInput(attrs={"class": "form-check-input", "role": "switch"}),
            "opens_at": forms.TimeInput(
                attrs={"class": "form-control tabular", "type": "time"}, format="%H:%M"
            ),
            "closes_at": forms.TimeInput(
                attrs={"class": "form-control tabular", "type": "time"}, format="%H:%M"
            ),
        }


OpeningHoursFormSet = modelformset_factory(OpeningHours, form=OpeningHoursForm, extra=0)


class MessageTemplateForm(forms.ModelForm):
    class Meta:
        model = MessageTemplate
        fields = ("title", "body", "is_active")
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control fw-bold"}),
            "body": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


MessageTemplateFormSet = modelformset_factory(MessageTemplate, form=MessageTemplateForm, extra=0)
