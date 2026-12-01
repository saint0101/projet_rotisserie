from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User, Workstation


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "get_full_name", "role", "phone", "has_pin", "is_active")
    list_filter = ("role", "is_active")
    fieldsets = (
        *(BaseUserAdmin.fieldsets or ()),
        ("Rôle et poste", {"fields": ("role", "phone", "color")}),
    )
    add_fieldsets = (
        *(BaseUserAdmin.add_fieldsets or ()),
        ("Rôle", {"fields": ("role", "first_name", "last_name")}),
    )

    @admin.display(boolean=True, description="PIN défini")
    def has_pin(self, obj: User) -> bool:
        return obj.has_pin


@admin.register(Workstation)
class WorkstationAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "is_active")
