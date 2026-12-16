from django.conf import settings
from django.utils.module_loading import import_string

from .authentication import IDENTIFIER, SIGNATURE


def validate_configuration():
    errors = []
    config = getattr(settings, "CODVERTS_CONNECTOR", {})

    if not isinstance(config, dict):
        return ["Connector configuration must be a dictionary."]

    installation = config.get("installation_id")

    if not isinstance(installation, str) or not IDENTIFIER.fullmatch(installation):
        errors.append("Invalid connector installation ID.")

    keys = config.get("keys")

    if not isinstance(keys, dict) or not keys:
        errors.append("Discovery credentials are missing.")
        keys = {}

    for key_id, secret in keys.items():
        if (
            not isinstance(key_id, str)
            or not IDENTIFIER.fullmatch(key_id)
            or not isinstance(secret, str)
            or not SIGNATURE.fullmatch(secret)
        ):
            errors.append("Invalid discovery credential configuration.")

    adapter_path = config.get("adapter")

    if not isinstance(adapter_path, str) or not adapter_path:
        errors.append("Account adapter is not configured.")
    else:
        try:
            adapter = import_string(adapter_path)()

            required = (
                "accounts",
                "search",
                "display_name",
                "login",
                "status",
                "is_privileged",
                "is_protected",
            )

            for method in required:
                if not callable(getattr(adapter, method, None)):
                    errors.append(f"Account adapter is missing {method}().")

            if config.get("enable_alternative_password_reset") is True:
                if config.get("enable_direct_password_reset") is not True:
                    errors.append(
                        "Alternative rotation requires direct password reset."
                    )

                if getattr(adapter, "discovery_only", True):
                    errors.append(
                        "Discovery-only adapters cannot enable alternative rotation."
                    )

                if not getattr(adapter, "alternative_rotation_policy", {}):
                    errors.append(
                        "Alternative rotation requires explicitly authorized accounts."
                    )

                for method in (
                    "alternative_identity_accounts",
                    "is_alternative_rotation_account",
                ):
                    if not callable(getattr(adapter, method, None)):
                        errors.append(
                            f"Alternative rotation requires {method}()."
                        )

            if config.get("enable_direct_password_reset") is True:
                for method in ("reset_admins", "is_rotation_account"):
                    if not callable(getattr(adapter, method, None)):
                        errors.append(
                            f"Password rotation requires {method}()."
                        )

        except Exception:
            errors.append("Account adapter could not be initialized.")

    if config.get("enable_direct_password_reset") is True:
        reset_keys = config.get("reset_keys")

        if not isinstance(reset_keys, dict) or not reset_keys:
            errors.append("Password reset credentials are missing.")
        else:
            for key_id, secret in reset_keys.items():
                if (
                    not isinstance(key_id, str)
                    or not IDENTIFIER.fullmatch(key_id)
                    or not isinstance(secret, str)
                    or not SIGNATURE.fullmatch(secret)
                ):
                    errors.append("Invalid password reset credentials.")

                if key_id in keys or secret in keys.values():
                    errors.append(
                        "Discovery and reset credentials must be distinct."
                    )

    return errors
