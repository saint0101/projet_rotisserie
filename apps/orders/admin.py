from django.contrib import admin

from apps.core.admin_mixins import ReadOnlyAdminMixin, ReadOnlyTabularInline

from .models import Order, OrderLine, OrderStatusEvent


class OrderLineInline(ReadOnlyTabularInline):
    model = OrderLine
    fields = ("product_name", "quantity", "unit_price", "options_unit_total", "line_total", "note")


class OrderStatusEventInline(ReadOnlyTabularInline):
    model = OrderStatusEvent
    fields = ("at", "from_status", "to_status", "actor", "workstation", "reason", "note")


@admin.register(Order)
class OrderAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    """Consultation seule : les commandes se créent et évoluent par les écrans métier (services)."""

    list_display = (
        "__str__",
        "service_date",
        "channel",
        "status",
        "customer_name",
        "total",
        "payment_status",
    )
    list_filter = ("service_date", "channel", "status", "payment_status", "is_reentered")
    search_fields = ("customer_name", "customer_phone", "platform_reference")
    date_hierarchy = "service_date"
    list_select_related = ("channel",)
    inlines = [OrderLineInline, OrderStatusEventInline]
