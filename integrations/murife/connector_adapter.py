"""Murife POS account policy for the Codverts connector."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.db.models import Q

from codverts_connector.alternative_policy import (
    validate_alternative_rotation_accounts,
)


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
ROTATION_EMAIL = "codverts@gmail.com"


class MurifeAccountAdapter:
    def __init__(self):
        config = getattr(settings, "CODVERTS_MURIFE_ACCOUNTS", {})
        self.company_id = config.get("company_id")
        protected = config.get("protected_user_ids")
        self.discovery_only = config.get("discovery_only") is True
        connector = getattr(settings, "CODVERTS_CONNECTOR", {})
        if self.discovery_only and (
            connector.get("reset_keys")
            or any(connector.get(flag) for flag in (
                "enable_direct_password_reset", "enable_reset_operations", "enable_staff_access",
            ))
        ):
            raise ImproperlyConfigured("Discovery-only Murife configuration cannot enable account operations.")
        if (
            type(self.company_id) is not int or self.company_id < 1
            or not isinstance(protected, (list, tuple)) or (not protected and not self.discovery_only)
            or any(type(user_id) is not int or user_id < 1 for user_id in protected)
        ):
            raise ImproperlyConfigured("Murife account discovery requires a company ID and protected user IDs.")
        self.protected_ids = frozenset(protected)
        self.rotation_user_id = config.get("rotation_superuser_id")
        if self.rotation_user_id is not None and (
            type(self.rotation_user_id) is not int or self.rotation_user_id < 1
            or self.rotation_user_id in self.protected_ids
        ):
            raise ImproperlyConfigured("The rotation super-admin must have an ID distinct from protected accounts.")
        if self.discovery_only and self.rotation_user_id is None:
            raise ImproperlyConfigured("Discovery-only Murife configuration requires the shared administrator ID.")
        staff = config.get("managed_staff_ids", [])
        if not isinstance(staff, (list, tuple)) or any(type(user_id) is not int or user_id < 1 for user_id in staff):
            raise ImproperlyConfigured("Managed staff accounts must be specified by positive account IDs.")
        self.managed_staff_ids = frozenset(staff) - self.protected_ids

        lookup_ids = config.get("email_lookup_user_ids", [])

        if not isinstance(lookup_ids, (list, tuple)) or any(
            type(user_id) is not int or user_id < 1
            for user_id in lookup_ids
        ):
            raise ImproperlyConfigured(
                "Email lookup accounts must be specified by positive account IDs."
            )

        self.email_lookup_user_ids = frozenset(lookup_ids)

        self.alternative_rotation_policy = (
            validate_alternative_rotation_accounts(
                config.get("alternative_rotation_accounts", []),
                protected_ids=self.protected_ids,
                rotation_user_id=self.rotation_user_id,
                lookup_ids=self.email_lookup_user_ids,
                discovery_only=self.discovery_only,
            )
        )

    def accounts(self):
        users = get_user_model().objects.filter(company_id=self.company_id)
        if self.discovery_only:
            users = users.filter(pk=self.rotation_user_id, email__iexact=ROTATION_EMAIL, is_staff=True, is_superuser=True)
        return users.prefetch_related("groups", "user_permissions")

    def email_lookup_accounts(self):
        if self.discovery_only:
            return self.accounts()

        allowed_ids = set(self.email_lookup_user_ids)

        if self.rotation_user_id is not None:
            allowed_ids.add(self.rotation_user_id)

        return get_user_model().objects.filter(
            company_id=self.company_id,
            pk__in=sorted(allowed_ids),
        )

    def alternative_identity_accounts(self):
        return get_user_model().objects.filter(
            company_id=self.company_id,
        )

    def alternative_rotation_accounts(self):
        return get_user_model().objects.filter(
            company_id=self.company_id,
            pk__in=sorted(self.alternative_rotation_policy),
            is_active=True,
            is_staff=True,
        )

    def is_alternative_rotation_account(self, user):
        expected_email = self.alternative_rotation_policy.get(user.pk)

        return (
            not self.discovery_only
            and expected_email is not None
            and user.pk not in self.protected_ids
            and user.pk != self.rotation_user_id
            and user.company_id == self.company_id
            and user.is_active
            and user.is_staff
            and isinstance(user.email, str)
            and user.email.lower() == expected_email
        )

    def reset_admins(self):
        staff = get_user_model().objects.filter(company_id=self.company_id, is_staff=True)
        if self.rotation_user_id is None:
            return staff.filter(is_superuser=False)
        return staff.filter(pk=self.rotation_user_id, email__iexact=ROTATION_EMAIL, is_superuser=True)

    def staff_access_accounts(self):
        return get_user_model().objects.filter(
            company_id=self.company_id, pk__in=self.managed_staff_ids, is_staff=True, is_superuser=False,
        ).exclude(email__iexact=ROTATION_EMAIL).exclude(pk=self.rotation_user_id)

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

    def is_rotation_account(self, user):
        return (
            user.pk == self.rotation_user_id
            and user.company_id == self.company_id
            and user.is_staff
            and user.is_superuser
            and (user.email or "").lower() == ROTATION_EMAIL
        )

    def is_protected(self, user):
        return user.pk in self.protected_ids or (user.is_superuser and not self.is_rotation_account(user))
