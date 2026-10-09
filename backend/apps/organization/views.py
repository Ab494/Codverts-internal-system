from django.db.models import Count
from rest_framework import filters, viewsets

from apps.accounts.permissions import ModuleRolePermission

from .models import Department
from .serializers import DepartmentSerializer


class DepartmentViewSet(viewsets.ModelViewSet):
    queryset = Department.objects.select_related("head").annotate(
        employee_count=Count("employees")
    )
    serializer_class = DepartmentSerializer
    permission_classes = [ModuleRolePermission]
    module = "organization"
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name"]
    ordering = ["name"]