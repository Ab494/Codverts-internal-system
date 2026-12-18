import hashlib
import secrets
from datetime import datetime, timedelta, timezone as utc_timezone

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import PermissionDenied

from .account_management_models import PasswordVaultSession
from .account_permissions import require_account_permission


REVOKED_TOKEN_DIGEST = "!" * 64


@sensitive_variables()
def session_digest(request):
    if request.auth is None:
        raise PermissionDenied("An authenticated session is required.")

    return hashlib.sha256(
        str(request.auth).encode()
    ).hexdigest()


@sensitive_variables()
def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


@sensitive_variables()
def authorize_operator(user):
    from .account_management import has_full_account_access

    require_account_permission(user, "view_vault")
    require_account_permission(user, "reveal_passwords")

    if not has_full_account_access(user):
        raise PermissionDenied("Password vault access is restricted.")


@sensitive_variables()
def unlock_vault(request, password):
    from .account_management import confirm_password

    user = get_user_model().objects.get(pk=request.user.pk)
    authorize_operator(user)
    confirm_password(user, password)

    binding = session_digest(request)
    token = secrets.token_urlsafe(32)
    expires_at = timezone.now() + timedelta(minutes=5)

    with transaction.atomic():
        user = get_user_model().objects.select_for_update().get(pk=user.pk)
        authorize_operator(user)

        if PasswordVaultSession.objects.filter(
            user=user,
            session_digest=binding,
            token_digest=REVOKED_TOKEN_DIGEST,
            expires_at__gt=timezone.now(),
        ).exists():
            raise PermissionDenied("This vault session has been revoked.")

        PasswordVaultSession.objects.filter(
            user=user,
            expires_at__lte=timezone.now(),
        ).delete()

        PasswordVaultSession.objects.update_or_create(
            user=user,
            session_digest=binding,
            defaults={
                "token_digest": token_digest(token),
                "expires_at": expires_at,
            },
        )

    return {"token": token, "expires_at": expires_at}


@sensitive_variables()
def require_vault_session(request, user, token, lock=False):
    authorize_operator(user)

    if not token:
        raise PermissionDenied("Unlock the password vault first.")

    sessions = PasswordVaultSession.objects.filter(
        user=user,
        session_digest=session_digest(request),
        token_digest=token_digest(token),
        expires_at__gt=timezone.now(),
    )

    if lock:
        sessions = sessions.select_for_update()

    session = sessions.first()

    if session is None or session.expires_at <= timezone.now():
        raise PermissionDenied("Vault unlock expired or was revoked.")


def lock_vault(request):
    with transaction.atomic():
        user = get_user_model().objects.select_for_update().get(
            pk=request.user.pk,
        )

        PasswordVaultSession.objects.filter(
            user=user,
            session_digest=session_digest(request),
        ).exclude(
            token_digest=REVOKED_TOKEN_DIGEST,
        ).delete()


@sensitive_variables()
def revoke_vault_session(request):
    binding = session_digest(request)

    try:
        expires_at = datetime.fromtimestamp(
            int(request.auth["exp"]),
            tz=utc_timezone.utc,
        )
    except (KeyError, TypeError, ValueError, OverflowError):
        raise PermissionDenied("Invalid authentication session.")

    with transaction.atomic():
        user = get_user_model().objects.select_for_update().get(
            pk=request.user.pk,
        )

        PasswordVaultSession.objects.update_or_create(
            user=user,
            session_digest=binding,
            defaults={
                "token_digest": REVOKED_TOKEN_DIGEST,
                "expires_at": expires_at,
            },
        )
