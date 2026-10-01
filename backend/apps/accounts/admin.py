from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Role, User


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_system", "updated_at")
    list_filter = ("is_system",)
    search_fields = ("name", "slug")
    filter_horizontal = ("permissions",)
    prepopulated_fields = {"slug": ("name",)}

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.is_system:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ("email",)
    search_fields = ("email", "first_name", "last_name", "phone")
    list_display = ("email", "first_name", "last_name", "is_active", "is_staff")
    list_filter = ("is_active", "is_staff", "is_superuser", "roles")
    search_fields = ("email", "first_name", "last_name", "phone")
    filter_horizontal = ("roles", "groups", "user_permissions")
    readonly_fields = ("date_joined", "last_login", "last_login_ip")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "phone")}),
        ("Access", {"fields": ("roles", "is_active", "is_staff", "is_superuser")}),
        ("Advanced permissions", {"classes": ("collapse",), "fields": ("groups", "user_permissions")}),
        ("Activity", {"fields": ("date_joined", "last_login", "last_login_ip")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "first_name",
                    "last_name",
                    "password1",
                    "password2",
                    "roles",
                ),
            },
        ),
    )