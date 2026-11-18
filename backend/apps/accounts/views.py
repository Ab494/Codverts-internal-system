from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .catalogue import CATALOGUE
from .models import Role
from .permissions import (
    FULL_ACCESS_ROLES,
    ModuleRolePermission,
    has_code,
    modules_for,
    user_codes,
    user_role_slugs,
)
from .serializers import RoleSerializer, UserSerializer

User = get_user_model()


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        return Response(
            {
                "id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "is_superuser": user.is_superuser,
                "roles": sorted(user_role_slugs(user)),
                "modules": modules_for(user),
                "permissions": sorted(user_codes(user)),
            }
        )


class UserPagination(PageNumberPagination):
    """Lets the Users table choose its page size, capped to keep responses small."""

    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


class UserViewSet(viewsets.ModelViewSet):
    """
    No DELETE: accounts are deactivated, never removed, so the audit trail
    always points at a real user.
    """

    serializer_class = UserSerializer
    pagination_class = UserPagination
    permission_classes = [ModuleRolePermission]
    module = "administration"
    action_codes = {
        "list": "administration.access_users",
        "retrieve": "administration.access_users",
        "create": "administration.add_users",
        "update": ("administration.edit_users", "administration.toggle_users"),
        "partial_update": ("administration.edit_users", "administration.toggle_users"),
    }
    http_method_names = ["get", "post", "patch", "head", "options"]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["is_active"]
    search_fields = ["email", "first_name", "last_name"]
    ordering_fields = ["first_name", "last_name", "email", "phone", "is_active", "last_login", "date_joined"]
    ordering = ["first_name", "last_name"]

    def get_queryset(self):
        qs = User.objects.prefetch_related("roles")
        if not self.request.user.is_superuser:
            qs = qs.filter(is_superuser=False)
        return qs

    def perform_update(self, serializer):
        user = self.request.user
        if set(self.request.data.keys()) - {"is_active"} and not has_code(user, "administration.edit_users"):
            raise PermissionDenied("You can only activate or deactivate users.")
        serializer.save()


class RoleViewSet(viewsets.ModelViewSet):
    queryset = Role.objects.annotate(user_count=Count("users")).prefetch_related("grants").order_by("name")
    serializer_class = RoleSerializer
    permission_classes = [ModuleRolePermission]
    module = "administration"
    action_codes = {
        "list": "administration.access_roles",
        "retrieve": "administration.access_roles",
        "catalogue": "administration.access_roles",
        "create": "administration.add_roles",
        "update": ("administration.edit_role_names", "administration.edit_role_permissions"),
        "partial_update": ("administration.edit_role_names", "administration.edit_role_permissions"),
        "destroy": "administration.delete_roles",
    }

    def _protect(self, role):
        if role.slug in FULL_ACCESS_ROLES:
            raise PermissionDenied(
                "Super Admin and Administrator always have every permission and cannot be changed."
            )

    def _admin_remains(self):
        return (
            User.objects.filter(is_active=True)
            .filter(
                Q(is_superuser=True)
                | Q(roles__slug__in=FULL_ACCESS_ROLES)
                | Q(roles__grants__code="administration.edit_role_permissions")
            )
            .exists()
        )

    def _guard(self):
        if not self._admin_remains():
            raise ValidationError("This change would leave nobody able to manage roles and users.")

    def perform_update(self, serializer):
        self._protect(serializer.instance)
        data, user = self.request.data, self.request.user
        if "name" in data and data["name"] != serializer.instance.name and not has_code(user, "administration.edit_role_names"):
            raise PermissionDenied("You cannot rename roles.")
        if "permission_codes" in data and not has_code(user, "administration.edit_role_permissions"):
            raise PermissionDenied("You cannot change role permissions.")
        with transaction.atomic():
            serializer.save()
            self._guard()

    def perform_destroy(self, instance):
        self._protect(instance)
        if instance.is_system:
            raise ValidationError("System roles cannot be deleted.")
        if instance.users.exists():
            raise ValidationError("Remove this role from its users first.")
        with transaction.atomic():
            instance.delete()
            self._guard()

    @action(detail=False, methods=["get"])
    def catalogue(self, request):
        return Response(
            [
                {
                    "module": module,
                    "label": label,
                    "actions": [{"code": f"{module}.{a}", "label": al} for a, al in actions],
                }
                for module, label, actions in CATALOGUE
            ]
        )