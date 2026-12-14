from django.core.exceptions import ValidationError
from django.core.validators import validate_email


def normalize_email(value):
    if not isinstance(value, str):
        raise ValidationError("Invalid email address.")

    email = value.strip().lower()

    if not email or len(email) > 254:
        raise ValidationError("Invalid email address.")

    validate_email(email)
    return email


def lookup_account(adapter, email):
    lookup_scope = getattr(adapter, "email_lookup_accounts", None)

    if not callable(lookup_scope):
        return {"status": "unsupported"}

    accounts = list(
        lookup_scope()
        .filter(email__iexact=email)
        .order_by("pk")[:2]
    )

    if not accounts:
        return {"status": "not_found"}

    if len(accounts) > 1:
        return {"status": "ambiguous"}

    user = accounts[0]

    if not isinstance(user.email, str) or user.email.lower() != email:
        return {"status": "not_found"}

    if adapter.is_protected(user):
        return {"status": "protected"}

    if not user.is_active:
        return {"status": "inactive"}

    if not adapter.is_privileged(user):
        return {"status": "not_eligible"}

    if not user.has_usable_password():
        return {"status": "not_eligible"}

    return {
        "status": "found",
        "account": {
            "id": str(user.pk),
            "email": email,
        },
    }
