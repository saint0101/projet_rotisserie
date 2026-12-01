from django.contrib import admin

from .models import Address, Customer, CustomerPhone


class PhoneInline(admin.TabularInline):
    model = CustomerPhone
    extra = 0


class AddressInline(admin.StackedInline):
    model = Address
    extra = 0


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "marketing_consent", "last_order_at")
    search_fields = ("name", "phones__number")
    inlines = [PhoneInline, AddressInline]
