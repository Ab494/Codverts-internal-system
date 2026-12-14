"""Restricted shared administrator account policy for Safgo POS."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.db.models import Q


ROTATION_EMAIL = "codverts@gmail.com"


class SafgoAccountAdapter:
    def __init__(self):
        config = getattr(settings, "CODVERTS_SAFGO_ACCOUNTS", {})
        connector = getattr(settings, "CODVERTS_CONNECTOR", {})

        if not isinstance(config, dict) or not isinstance(connector, dict):
            raise ImproperlyConfigured("Invalid Safgo connector configuration.")

        self.company_id = config.get("company_id")
        self.rotation_user_id = config.get("rotation_superuser_id")
        self.discovery_only = config.get("discovery_only", True)

        if (
            type(self.company_id) is not int
            or self.company_id < 1
            or type(self.rotation_user_id) is not int
            or self.rotation_user_id < 1
            or type(self.discovery_only) is not bool
        ):
            raise ImproperlyConfigured("Invalid Safgo account policy.")

        if connector.get("enable_staff_access") or connector.get(
            "enable_reset_operations"
        ):
            raise ImproperlyConfigured(
                "Safgo does not support staff or email reset operations."
            )

        if self.discovery_only and (
            connector.get("reset_keys")
            or connector.get("enable_direct_password_reset")
        ):
            raise ImproperlyConfigured(
                "Discovery-only Safgo cannot enable password rotation."
            )

        lookup_ids = config.get("email_lookup_user_ids", [])

        if not isinstance(lookup_ids, (list, tuple)) or any(
            type(user_id) is not int or user_id < 1
            for user_id in lookup_ids
        ):
            raise ImproperlyConfigured(
                "Email lookup accounts must be specified by positive account IDs."
            )

        self.email_lookup_user_ids = frozenset(lookup_ids)

    def accounts(self):
        return get_user_model().objects.filter(
            pk=self.rotation_user_id,
            company_id=self.company_id,
            email__iexact=ROTATION_EMAIL,
            is_staff=True,
            is_superuser=True,
        )

    def email_lookup_accounts(self):
        if self.discovery_only:
            return self.accounts()

        allowed_ids = self.email_lookup_user_ids | {
            self.rotation_user_id,
        }

        return get_user_model().objects.filter(
            company_id=self.company_id,
            pk__in=sorted(allowed_ids),
        )

    def reset_admins(self):
        if self.discovery_only:
            return get_user_model().objects.none()

        return self.accounts().filter(is_active=True)

    def staff_access_accounts(self):
        return get_user_model().objects.none()

    def search(self, queryset, search):
        for term in search.split():
            queryset = queryset.filter(
                Q(username__icontains=term)
                | Q(email__icontains=term)
            )
        return queryset

    def display_name(self, user):
        return user.username

    def login(self, user):
        return user.email

    def status(self, user):
        return "active" if user.is_active else "suspended"

    def is_privileged(self, user):
        return user.is_staff and user.is_superuser

    def is_rotation_account(self, user):
        return (
            user.pk == self.rotation_user_id
            and user.company_id == self.company_id
            and user.is_staff
            and user.is_superuser
            and (user.email or "").lower() == ROTATION_EMAIL
        )

    def is_protected(self, user):
        return not self.is_rotation_account(user)
