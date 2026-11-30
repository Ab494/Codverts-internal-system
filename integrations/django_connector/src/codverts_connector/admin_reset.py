"""Native Django confirmation for locally issued administrator reset links."""

from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.contrib.auth.views import INTERNAL_RESET_SESSION_TOKEN, PasswordResetConfirmView
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils.module_loading import import_string
from django.views.generic import TemplateView

from .authentication import configuration


class AdminResetTokenGenerator(PasswordResetTokenGenerator):
    key_salt = "codverts_connector.admin_reset"


admin_reset_token = AdminResetTokenGenerator()


def eligible_admin(user_id, *, lock=False):
    adapter_path = configuration().get("adapter")
    if not adapter_path:
        return None
    adapter = import_string(adapter_path)()
    queryset = adapter.reset_admins().filter(is_active=True)
    if lock:
        queryset = queryset.select_for_update()
    try:
        user = queryset.filter(pk=user_id).first()
    except (ValidationError, ValueError, TypeError):
        return None
    if user and user.email and user.has_usable_password() and not adapter.is_protected(user):
        return user
    return None


def send_admin_reset_link(user_id):
    """Called by trusted application code after authorization. No remote route issues links."""
    user = eligible_admin(user_id)
    if user is None:
        return False
    origin = configuration().get("reset_origin", "")
    parsed = urlsplit(origin)
    if (
        parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
        or parsed.path not in ("", "/") or parsed.query or parsed.fragment
        or any(character.isspace() or character == "\\" for character in origin)
    ):
        raise ImproperlyConfigured("Configure an HTTPS origin for administrator reset links.")
    path = reverse("codverts-connector-admin-reset-confirm", kwargs={
        "uidb64": urlsafe_base64_encode(force_bytes(user.pk)),
        "token": admin_reset_token.make_token(user),
    })
    sent = send_mail(
        "Reset your administrator password",
        f"An authorized administrator requested a password reset for your account.\n\n"
        f"Set a new password: {origin.rstrip('/')}{path}\n\n"
        "If you weren't expecting this, contact your system administrator.",
        settings.DEFAULT_FROM_EMAIL, [user.email],
    )
    return sent == 1


class AdminResetConfirmView(PasswordResetConfirmView):
    template_name = "codverts_connector/admin_reset_confirm.html"
    token_generator = admin_reset_token

    def get_success_url(self):
        return reverse("codverts-connector-admin-reset-complete")

    def dispatch(self, request, *args, **kwargs):
        if not request.is_secure() or not configuration().get("reset_origin"):
            return HttpResponseBadRequest("Password reset is unavailable.")
        response = super().dispatch(request, *args, **kwargs)
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    def get_user(self, uidb64):
        user = super().get_user(uidb64)
        return eligible_admin(user.pk) if user is not None else None

    @transaction.atomic
    def form_valid(self, form):
        user = eligible_admin(form.user.pk, lock=True)
        token = self.request.session.get(INTERNAL_RESET_SESSION_TOKEN)
        if user is None or not self.token_generator.check_token(user, token):
            self.validlink = False
            return self.render_to_response(self.get_context_data(form=None))
        form.user = user
        return super().form_valid(form)


class AdminResetCompleteView(TemplateView):
    template_name = "codverts_connector/admin_reset_complete.html"
