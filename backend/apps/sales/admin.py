from django.contrib import admin

from .models import Lead, Opportunity, Quotation, QuotationItem, SalesOrder


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("company_name", "status", "source", "assigned_to", "updated_at")
    list_filter = ("status", "source")
    search_fields = ("company_name", "contact_name", "email")
    autocomplete_fields = ("assigned_to", "converted_client", "created_by")


@admin.register(Opportunity)
class OpportunityAdmin(admin.ModelAdmin):
    list_display = ("name", "client", "stage", "estimated_value", "salesperson", "expected_close_date")
    list_filter = ("stage",)
    search_fields = ("name", "client__name")
    autocomplete_fields = ("client", "salesperson", "created_by")


class QuotationItemInline(admin.TabularInline):
    model = QuotationItem
    extra = 1


@admin.register(Quotation)
class QuotationAdmin(admin.ModelAdmin):
    list_display = ("reference", "opportunity", "status", "issue_date", "total")
    list_filter = ("status",)
    search_fields = ("reference", "opportunity__name", "opportunity__client__name")
    autocomplete_fields = ("opportunity", "created_by")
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