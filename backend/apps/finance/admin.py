from django.contrib import admin

from .models import Invoice, InvoiceItem


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 1


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("reference", "client", "status", "issue_date", "due_date", "total_display")
    list_filter = ("status",)
    search_fields = ("reference", "client__name")
    autocomplete_fields = ("client", "project", "sales_order", "created_by")
    readonly_fields = ("reference",)
    inlines = [InvoiceItemInline]

    @admin.display(description="Total")
    def total_display(self, obj):
        return obj.total