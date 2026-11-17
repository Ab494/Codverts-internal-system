from django.contrib.auth import get_user_model
from django.db.models import Count
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Role
from .permissions import ModuleRolePermission, modules_for, user_codes, user_role_slugs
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


class RoleViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Role.objects.annotate(user_count=Count("users")).order_by("name")
    serializer_class = RoleSerializer
    permission_classes = [ModuleRolePermission]
    module = "administration"