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


def eligible_alternative_admin(adapter, remote_id, expected_email, *, lock=False):
    """Resolve an explicitly authorized administrator without changing legacy policy."""

    if getattr(adapter, "discovery_only", True):
        return None

    scope = getattr(adapter, "alternative_identity_accounts", None)
    authorized = getattr(adapter, "is_alternative_rotation_account", None)

    if not callable(scope) or not callable(authorized):
        return None

    if (
        not isinstance(remote_id, str)
        or not 1 <= len(remote_id) <= 255
        or any(ord(char) < 32 for char in remote_id)
    ):
        return None

    try:
        email = normalize_email(expected_email)

        if email == SHARED_ADMIN_EMAIL:
            return None

        queryset = scope()

        if lock:
            queryset = queryset.select_for_update()

        accounts = list(
            queryset.filter(email__iexact=email)
            .order_by("pk")[:2]
        )

    except (ValidationError, ValueError, TypeError):
        return None

    if len(accounts) != 1:
        return None

    user = accounts[0]

    if (
        str(user.pk) != remote_id
        or not isinstance(user.email, str)
        or user.email.lower() != email
        or not user.is_active
        or not authorized(user)
        or not adapter.is_privileged(user)
        or not user.has_usable_password()
    ):
        return None

    return user



def lookup_alternative_admin(adapter, email):
    """Resolve an explicitly authorized alternative administrator."""

    email = normalize_email(email)

    if email == SHARED_ADMIN_EMAIL:
        return {"status": "not_eligible"}

    policy = getattr(adapter, "alternative_rotation_policy", {})

    candidates = [
        str(account_id)
        for account_id, expected_email in policy.items()
        if expected_email == email
    ]

    if len(candidates) != 1:
        return {"status": "not_eligible"}

    user = eligible_alternative_admin(
        adapter, candidates[0], email,
    )

    if user is None:
        return {"status": "not_eligible"}

    return {
        "status": "found",
        "account": {
            "id": str(user.pk),
            "email": email,
        },
    }
