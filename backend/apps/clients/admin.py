from django.contrib import admin

from .models import Client, ClientActivity, ClientContact, ClientDocument


class ClientContactInline(admin.TabularInline):
    model = ClientContact
    extra = 1


class ClientActivityInline(admin.TabularInline):
    model = ClientActivity
    extra = 0
    readonly_fields = ("created_at",)
    fields = ("activity_type", "summary", "occurred_at", "logged_by", "created_at")


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("name", "status", "account_manager", "industry", "updated_at")
    list_filter = ("status", "industry")
    search_fields = ("name", "email", "phone")
    prepopulated_fields = {"slug": ("name",)}
    autocomplete_fields = ("account_manager", "created_by")
    inlines = [ClientContactInline, ClientActivityInline]


@admin.register(ClientContact)
class ClientContactAdmin(admin.ModelAdmin):
    list_display = ("first_name", "last_name", "client", "job_title", "is_primary")
    list_filter = ("is_primary",)
    search_fields = ("first_name", "last_name", "email", "client__name")
    autocomplete_fields = ("client",)


@admin.register(ClientDocument)
class ClientDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "client", "uploaded_by", "uploaded_at")
    search_fields = ("title", "client__name")
    autocomplete_fields = ("client",)


@admin.register(ClientActivity)
class ClientActivityAdmin(admin.ModelAdmin):
    list_display = ("client", "activity_type", "summary", "occurred_at", "logged_by")
    list_filter = ("activity_type",)
    search_fields = ("summary", "client__name")
    autocomplete_fields = ("client",)
    date_hierarchy = "occurred_at"