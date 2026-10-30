from django.contrib import admin

from .models import Deployment, Module, System


@admin.register(System)
class SystemAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "status", "owner")
    list_filter = ("kind", "status")
    search_fields = ("name",)


@admin.register(Module)
class ModuleAdmin(admin.ModelAdmin):
    list_display = ("name", "system", "status", "owner")
    list_filter = ("status",)
    search_fields = ("name", "system__name")


@admin.register(Deployment)
class DeploymentAdmin(admin.ModelAdmin):
    list_display = ("system", "client", "status", "plan", "monthly_price")
    list_filter = ("status",)
    search_fields = ("system__name", "client__name")
