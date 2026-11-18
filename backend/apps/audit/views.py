from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import ModuleRolePermission

from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AuditLog.objects.select_related("actor")
    serializer_class = AuditLogSerializer
    permission_classes = [ModuleRolePermission]
    module = "administration"
    action_codes = {
        "list": "administration.access_audit",
        "retrieve": "administration.access_audit",
        "model_labels": "administration.access_audit",
    }
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["action", "model_label", "actor"]
    search_fields = ["object_repr", "actor__email"]
    ordering = ["-created_at"]

    @action(detail=False, methods=["get"], url_path="model-labels")
    def model_labels(self, request):
        labels = (
            AuditLog.objects.exclude(model_label="")
            .order_by("model_label")
            .values_list("model_label", flat=True)
            .distinct()
        )
        return Response(list(labels))
