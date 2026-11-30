from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from codverts_connector.admin_reset import send_admin_reset_link
from .test_connector import CONFIG


@override_settings(CODVERTS_CONNECTOR={**CONFIG, "reset_origin": "https://pos.example.test"})
class AdminResetTests(TestCase):
    def create_account(self, name, *, staff=True, domain="allowed.test"):
        return get_user_model().objects.create_user(
            username=name, email=f"{name}@{domain}", is_staff=staff, password="old-fixture-password",
        )

    def reset_path(self):
        link = next(line.split("Set a new password: ", 1)[1] for line in mail.outbox[-1].body.splitlines()
                    if line.startswith("Set a new password: "))
        self.assertEqual(urlsplit(link).netloc, "pos.example.test")
        return urlsplit(link).path

    def test_reset_is_limited_to_scoped_administrators_and_uses_native_password_flow(self):
        admin = self.create_account("admin")
        for target in (self.create_account("ordinary", staff=False), self.create_account("emergency"),
                       self.create_account("outside", domain="other.test")):
            self.assertFalse(send_admin_reset_link(target.pk))
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(send_admin_reset_link(admin.pk))
        self.assertEqual(mail.outbox[0].to, [admin.email])
        path = self.reset_path()
        first = self.client.get(path, secure=True)
        self.assertEqual(first.status_code, 302)
        self.assertEqual(first.headers["Referrer-Policy"], "no-referrer")
        self.assertTrue(first.url.endswith("/set-password/"))
        response = self.client.post(first.url, {
            "new_password1": "new-fixture-password", "new_password2": "new-fixture-password",
        }, secure=True)
        self.assertRedirects(response, reverse("codverts-connector-admin-reset-complete"))
        admin.refresh_from_db()
        self.assertFalse(admin.check_password("old-fixture-password"))
        self.assertTrue(admin.check_password("new-fixture-password"))
        rejected = self.client.get(path, secure=True)
        self.assertContains(rejected, "invalid or expired")

    def test_an_ordinary_reset_token_cannot_use_the_admin_flow(self):
        admin = self.create_account("admin")
        path = reverse("codverts-connector-admin-reset-confirm", kwargs={
            "uidb64": urlsafe_base64_encode(force_bytes(admin.pk)), "token": default_token_generator.make_token(admin),
        })
        self.assertContains(self.client.get(path, secure=True), "invalid or expired")

    def test_admin_demoted_after_issuance_cannot_reset(self):
        admin = self.create_account("admin")
        self.assertTrue(send_admin_reset_link(admin.pk))
        first = self.client.get(self.reset_path(), secure=True)
        admin.is_staff = False
        admin.save(update_fields=["is_staff"])
        blocked = self.client.post(first.url, {
            "new_password1": "new-fixture-password", "new_password2": "new-fixture-password",
        }, secure=True)
        self.assertContains(blocked, "invalid or expired")
        admin.refresh_from_db()
        self.assertTrue(admin.check_password("old-fixture-password"))
