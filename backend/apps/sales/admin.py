from django.contrib import admin

from .models import Quotation, QuotationItem, SalesOrder


class QuotationItemInline(admin.TabularInline):
    model = QuotationItem
    extra = 1


@admin.register(Quotation)
class QuotationAdmin(admin.ModelAdmin):
    list_display = ("reference", "client", "status", "issue_date", "total")
    list_filter = ("status",)
    search_fields = ("reference", "client__name")
    autocomplete_fields = ("client", "created_by")
    readonly_fields = ("reference",)
    inlines = [QuotationItemInline]

    @admin.display(description="Total")
    def total(self, obj):
        return obj.total


@admin.register(SalesOrder)
class SalesOrderAdmin(admin.ModelAdmin):
    list_display = ("reference", "client", "status", "order_date", "total_value", "salesperson")
    list_filter = ("status",)
    search_fields = ("reference", "client__name")
    autocomplete_fields = ("quotation", "client", "salesperson", "account_manager", "created_by")
    readonly_fields = ("reference",)
