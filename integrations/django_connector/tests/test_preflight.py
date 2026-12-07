from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from codverts_connector.validation import validate_configuration


class DemoAdapter:
    def accounts(self):
        pass

    def search(self, queryset, term):
        pass

    def display_name(self, user):
        pass

    def login(self, user):
        pass

    def status(self, user):
        pass

    def is_privileged(self, user):
        pass

    def is_protected(self, user):
        pass

    def reset_admins(self):
        pass

    def is_rotation_account(self, user):
        pass


VALID_CONFIG = {
    "installation_id": "demo-installation",
    "keys": {"discovery": "ab" * 32},
    "adapter": "tests.test_preflight.DemoAdapter",
}


class PreflightTests(TestCase):

    @override_settings(CODVERTS_CONNECTOR=VALID_CONFIG)
    def test_valid_configuration(self):
        self.assertEqual(validate_configuration(), [])

    @override_settings(CODVERTS_CONNECTOR={})
    def test_missing_configuration(self):
        self.assertTrue(validate_configuration())

    @override_settings(CODVERTS_CONNECTOR={
        **VALID_CONFIG,
        "keys": {"discovery": "invalid-secret"},
    })
    def test_invalid_credentials(self):
        self.assertIn(
            "Invalid discovery credential configuration.",
            validate_configuration(),
        )

    @override_settings(CODVERTS_CONNECTOR={
        **VALID_CONFIG,
        "adapter": "invalid.adapter.Class",
    })
    def test_invalid_adapter(self):
        self.assertIn(
            "Account adapter could not be initialized.",
            validate_configuration(),
        )

    @override_settings(CODVERTS_CONNECTOR={
        **VALID_CONFIG,
        "enable_direct_password_reset": True,
        "reset_keys": {"reset": "ab" * 32},
    })
    def test_shared_credentials_rejected(self):
        self.assertIn(
            "Discovery and reset credentials must be distinct.",
            validate_configuration(),
        )

    @override_settings(CODVERTS_CONNECTOR=VALID_CONFIG)
    def test_preflight_passes(self):
        stdout = StringIO()

        call_command(
            "check_codverts_connector",
            mount="/",
            stdout=stdout,
        )

        self.assertIn(
            "Local installation checks passed.",
            stdout.getvalue(),
        )

    @override_settings(CODVERTS_CONNECTOR=VALID_CONFIG)
    def test_invalid_mount_rejected(self):
        with self.assertRaises(CommandError):
            call_command(
                "check_codverts_connector",
                mount="/invalid",
                stdout=StringIO(),
            )

    @override_settings(CODVERTS_CONNECTOR=VALID_CONFIG)
    def test_unsupported_django_rejected(self):
        with patch("django.VERSION", (4, 1, 5, "final", 0)):
            with self.assertRaises(CommandError):
                call_command(
                    "check_codverts_connector",
                    mount="/",
                    stdout=StringIO(),
                )
