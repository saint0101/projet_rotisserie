from django.contrib import admin

from .models import CashDeposit, CashSession, CourierProfile, Delivery, DeliveryAttempt


@admin.register(CourierProfile)
class CourierProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "vehicle", "is_available")


class AttemptInline(admin.TabularInline):
    model = DeliveryAttempt
    extra = 0


@admin.register(Delivery)
class DeliveryAdmin(admin.ModelAdmin):
    list_display = ("order", "mode", "courier", "assigned_at")
    list_filter = ("mode",)
    inlines = [AttemptInline]


class DepositInline(admin.TabularInline):
    model = CashDeposit
    extra = 0


@admin.register(CashSession)
class CashSessionAdmin(admin.ModelAdmin):
    list_display = (
        "courier",
        "status",
        "opened_at",
        "expected_amount",
        "remitted_amount",
        "difference",
    )
    list_filter = ("status",)
    inlines = [DepositInline]
