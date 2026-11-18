from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from apps.accounts.permissions import ModuleRolePermission

from .models import Quotation, SalesOrder
from .pagination import SalesOrderPagination
from .serializers import QuotationSerializer, SalesOrderSerializer


class QuotationViewSet(viewsets.ModelViewSet):
    queryset = Quotation.objects.select_related("client").prefetch_related("items")
    serializer_class = QuotationSerializer
    permission_classes = [ModuleRolePermission]
    module = "sales"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "client"]
    search_fields = ["reference", "client__name"]
    ordering = ["-issue_date"]


class SalesOrderViewSet(viewsets.ModelViewSet):
    queryset = SalesOrder.objects.select_related("quotation", "client", "salesperson", "account_manager")
    serializer_class = SalesOrderSerializer
    permission_classes = [ModuleRolePermission]
    module = "sales"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    pagination_class = SalesOrderPagination
    filterset_fields = ["status", "client", "salesperson"]
    search_fields = ["reference", "client__name"]
    ordering_fields = ["reference", "client__name", "status", "order_date", "total_value", "created_at"]
    ordering = ["-order_date"]