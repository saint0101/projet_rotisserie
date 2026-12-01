from django.contrib import admin

from .models import Category, Option, OptionGroup, Product, ProductPrice


class ProductPriceInline(admin.TabularInline):
    model = ProductPrice
    extra = 0


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "is_available", "is_active", "needs_preparation")
    list_filter = ("category", "is_available", "is_active")
    list_editable = ("is_available",)
    search_fields = ("name", "short_name")
    filter_horizontal = ("option_groups",)
    inlines = [ProductPriceInline]


class OptionInline(admin.TabularInline):
    model = Option
    extra = 0


@admin.register(OptionGroup)
class OptionGroupAdmin(admin.ModelAdmin):
    list_display = ("name", "is_required", "max_choices")
    inlines = [OptionInline]


admin.site.register(Category)
