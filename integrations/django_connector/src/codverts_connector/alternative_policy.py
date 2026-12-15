"""Explicit authorization policy for alternative administrator rotation."""

from django.core.exceptions import ImproperlyConfigured, ValidationError

from .email_lookup import normalize_email


SHARED_ADMIN_EMAIL = "codverts@gmail.com"


def validate_alternative_rotation_accounts(
    entries,
    *,
    protected_ids=(),
    rotation_user_id=None,
    lookup_ids=(),
    discovery_only=False,
):
    """Validate explicit account ID and email bindings."""

    if not isinstance(entries, (list, tuple)):
        raise ImproperlyConfigured(
            "Alternative rotation accounts must be a list."
        )

    if entries and discovery_only:
        raise ImproperlyConfigured(
            "Discovery-only connectors cannot authorize alternative rotation."
        )

    authorized = {}
    emails = set()
    protected_ids = frozenset(protected_ids)
    lookup_ids = frozenset(lookup_ids)

    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {
            "user_id", "email",
        }:
            raise ImproperlyConfigured(
                "Alternative rotation requires an account ID and email."
            )

        user_id = entry["user_id"]

        if type(user_id) is not int or user_id < 1:
            raise ImproperlyConfigured(
                "Alternative rotation requires positive account IDs."
            )

        if (
            user_id in protected_ids
            or user_id == rotation_user_id
            or user_id not in lookup_ids
        ):
            raise ImproperlyConfigured(
                "Alternative rotation account is outside the permitted scope."
            )

        try:
            email = normalize_email(entry["email"])
        except ValidationError:
            raise ImproperlyConfigured(
                "Invalid alternative administrator email."
            ) from None

        if (
            email == SHARED_ADMIN_EMAIL
            or email in emails
            or user_id in authorized
        ):
            raise ImproperlyConfigured(
                "Duplicate or reserved alternative administrator identity."
            )

        authorized[user_id] = email
        emails.add(email)

    return authorized
