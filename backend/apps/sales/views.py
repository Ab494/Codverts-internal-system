from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from apps.accounts.permissions import ModuleRolePermission
from rest_framework.response import Response

from .models import Lead, Opportunity, Quotation, SalesOrder
from .pagination import SalesOrderPagination
from .serializers import (
    LeadConvertSerializer,
    LeadSerializer,
    OpportunitySerializer,
    QuotationSerializer,
    SalesOrderSerializer,
)


class LeadViewSet(viewsets.ModelViewSet):
    queryset = Lead.objects.select_related("assigned_to", "converted_client")
    serializer_class = LeadSerializer
    permission_classes = [ModuleRolePermission]
    module = "sales"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "source", "assigned_to"]
    search_fields = ["company_name", "contact_name", "email"]
    ordering_fields = ["created_at", "company_name"]
    ordering = ["-created_at"]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    @action(detail=True, methods=["post"])
    def convert(self, request, pk=None):
        lead = self.get_object()
        serializer = LeadConvertSerializer(
            data=request.data, context={"lead": lead, "request": request}
        )
        serializer.is_valid(raise_exception=True)
        result = serializer.save()
        return Response(
            {
                "client_id": result["client"].id,
                "client_name": result["client"].name,
                "opportunity_id": result["opportunity"].id,
            },
            status=status.HTTP_201_CREATED,
        )


class OpportunityViewSet(viewsets.ModelViewSet):
    queryset = Opportunity.objects.select_related("client", "salesperson")
    serializer_class = OpportunitySerializer
    permission_classes = [ModuleRolePermission]
    module = "sales"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["stage", "client", "salesperson"]
    search_fields = ["name", "client__name"]
    ordering_fields = ["created_at", "expected_close_date", "estimated_value"]
    ordering = ["-created_at"]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class QuotationViewSet(viewsets.ModelViewSet):
    queryset = Quotation.objects.select_related("opportunity", "opportunity__client").prefetch_related("items")
    serializer_class = QuotationSerializer
    permission_classes = [ModuleRolePermission]
    module = "sales"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "opportunity"]
    search_fields = ["reference", "opportunity__name"]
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