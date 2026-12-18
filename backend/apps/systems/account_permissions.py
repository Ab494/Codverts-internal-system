from rest_framework.exceptions import PermissionDenied

from apps.accounts.permissions import has_code


def has_account_permission(user, action):
    if not user or not user.is_authenticated or not user.is_active:
        return False

    if user.is_superuser:
        return True

    return (
        has_code(user, "account_management.access")
        and has_code(user, f"account_management.{action}")
    )


def require_account_permission(user, action):
    if not has_account_permission(user, action):
        raise PermissionDenied(
            "You do not have permission to perform this Account Management action."
        )
