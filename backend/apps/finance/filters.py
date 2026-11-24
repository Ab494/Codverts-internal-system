from django_filters import rest_framework as filters

from .models import Invoice


class InvoiceFilter(filters.FilterSet):
    # ?unlinked=true  -> invoices not attached to any system/project
    # ?unlinked=false -> invoices that are attached to one
    unlinked = filters.BooleanFilter(method="filter_unlinked")

    class Meta:
        model = Invoice
        fields = ["status", "client", "project", "invoice_type", "plan"]

    def filter_unlinked(self, queryset, name, value):
        if value is None:
            return queryset
        return queryset.filter(project__isnull=bool(value))
