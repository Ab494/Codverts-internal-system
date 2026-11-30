"""Murife POS account policy for the Codverts read-only connector."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.db.models import Q


PRIVILEGED_FLAGS = (
    "is_staff",
    "is_superuser",
    "is_accountant",
    "is_stockist",
    "is_manager",
    "is_team_lead",
    "is_scout_lead",
    "is_super_agent",
    "can_delete_serials",
    "manage_agents",
    "manage_admins",
    "access_all_countries",
    "view_sales_margins",
    "view_stock_summary_values",
    "manage_commission_settings",
    "manage_commission_payments",
    "edit_sales_purchases",
)


class MurifeAccountAdapter:
    def __init__(self):
        config = getattr(settings, "CODVERTS_MURIFE_ACCOUNTS", {})
        self.company_id = config.get("company_id")
        protected = config.get("protected_user_ids")
        if (
            type(self.company_id) is not int or self.company_id < 1
            or not isinstance(protected, (list, tuple)) or not protected
            or any(type(user_id) is not int or user_id < 1 for user_id in protected)
        ):
            raise ImproperlyConfigured("Murife account discovery requires a company ID and protected user IDs.")
        self.protected_ids = frozenset(protected)

    def accounts(self):
        users = get_user_model().objects.filter(company_id=self.company_id)
        return users.prefetch_related("groups", "user_permissions")

    def reset_admins(self):
        return get_user_model().objects.filter(company_id=self.company_id, is_staff=True)

    def search(self, queryset, search):
        for term in search.split():
            queryset = queryset.filter(
                Q(first_name__icontains=term) | Q(last_name__icontains=term) | Q(email__icontains=term),
            )
        return queryset

    def display_name(self, user):
        return user.get_full_name() or user.email

    def login(self, user):
        return user.email

    def status(self, user):
        return "active" if user.is_active else "suspended"

    def is_privileged(self, user):
        return (
            any(getattr(user, flag) for flag in PRIVILEGED_FLAGS)
            or user.groups.exists()
            or user.user_permissions.exists()
        )

    def is_protected(self, user):
        return user.is_superuser or user.pk in self.protected_ids
