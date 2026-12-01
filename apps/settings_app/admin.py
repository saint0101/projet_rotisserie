from django.contrib import admin

from .models import (
    BusinessSettings,
    Channel,
    DeliveryZone,
    MessageTemplate,
    Neighborhood,
    OpeningHours,
    Reason,
)


@admin.register(BusinessSettings)
class BusinessSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request, obj=None) -> bool:
        return not BusinessSettings.objects.exists()

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Channel)
class ChannelAdmin(admin.ModelAdmin):
    list_display = (
        "label",
        "code",
        "price_list",
        "is_platform",
        "is_counter",
        "default_delivery_mode",
        "is_active",
    )
    list_editable = ("is_active",)


class NeighborhoodInline(admin.TabularInline):
    model = Neighborhood
    extra = 1


@admin.register(DeliveryZone)
class DeliveryZoneAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "fee",
        "travel_minutes",
        "served_internally",
        "is_out_of_zone",
        "is_active",
    )
    inlines = [NeighborhoodInline]


@admin.register(Neighborhood)
class NeighborhoodAdmin(admin.ModelAdmin):
    list_display = ("name", "zone")
    list_filter = ("zone",)
    search_fields = ("name",)


@admin.register(Reason)
class ReasonAdmin(admin.ModelAdmin):
    list_display = ("label", "kind", "requires_note", "is_active")
    list_filter = ("kind",)


admin.site.register(OpeningHours)
admin.site.register(MessageTemplate)
