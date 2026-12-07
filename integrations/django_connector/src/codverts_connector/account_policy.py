from django.conf import settings
from django.utils.module_loading import import_string

from .admin_reset import eligible_admin
from .operations import operations_enabled


SHARED_ADMIN_EMAIL = "codverts@gmail.com"


def validate_shared_admin():
    config = getattr(settings, "CODVERTS_CONNECTOR", {})
    errors = []

    try:
        adapter = import_string(config["adapter"])()

        accounts = list(
            adapter.accounts()
            .filter(email__iexact=SHARED_ADMIN_EMAIL)
            .order_by("pk")[:2]
        )

        if not accounts:
            return ["Shared administrator not found in the configured scope."]

        if len(accounts) != 1:
            return ["Multiple shared administrator accounts found."]

        user = accounts[0]

        if not user.is_active:
            errors.append("Shared administrator is inactive.")

        if not adapter.is_privileged(user):
            errors.append("Shared administrator is not privileged.")

        if not user.has_usable_password():
            errors.append("Shared administrator has no usable password.")

        rotation_identity = getattr(adapter, "is_rotation_account", None)

        if not callable(rotation_identity) or not rotation_identity(user):
            errors.append("Shared administrator is not designated for rotation.")

        if adapter.is_protected(user):
            errors.append("Shared administrator is protected from rotation.")

        if config.get("enable_direct_password_reset") is True:
            if not operations_enabled(config):
                errors.append("Password rotation operations are not enabled.")
            elif eligible_admin(user.pk) is None:
                errors.append("Shared administrator is not eligible for password rotation.")

    except Exception:
        return ["Shared administrator policy could not be verified."]

    return errors
