import django

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from codverts_connector.account_policy import validate_shared_admin
from tests.test_connector import TestAdapter


class SharedAdminAdapter(TestAdapter):
    def accounts(self):
        return get_user_model().objects.filter(is_superuser=True)

    def is_rotation_account(self, user):
        return user.username == "shared-admin"


CONFIG = {
    "installation_id": "test-shared-admin",
    "keys": {"discovery": "ab" * 32},
    "adapter": "tests.test_account_policy.SharedAdminAdapter",
}


@override_settings(CODVERTS_CONNECTOR=CONFIG)
class SharedAdminPolicyTests(TestCase):
    def create_admin(self, **changes):
        values = {
            "username": "shared-admin",
            "email": "codverts@gmail.com",
            "is_staff": True,
            "is_superuser": True,
            "is_active": True,
            "password": "fixture-password-only",
        }
        values.update(changes)
        return get_user_model().objects.create_user(**values)

    def test_valid_shared_admin(self):
        self.create_admin()
        self.assertEqual(validate_shared_admin(), [])

    def test_missing_shared_admin(self):
        self.assertIn(
            "Shared administrator not found in the configured scope.",
            validate_shared_admin(),
        )

    def test_duplicate_shared_admin(self):
        self.create_admin()
        self.create_admin(username="duplicate")
        self.assertIn(
            "Multiple shared administrator accounts found.",
            validate_shared_admin(),
        )

    def test_inactive_shared_admin(self):
        self.create_admin(is_active=False)
        self.assertIn(
            "Shared administrator is inactive.",
            validate_shared_admin(),
        )

    def test_unprivileged_shared_admin(self):
        self.create_admin(is_staff=False)
        self.assertIn(
            "Shared administrator is not privileged.",
            validate_shared_admin(),
        )

    def test_protected_shared_admin(self):
        self.create_admin(username="emergency")
        self.assertIn(
            "Shared administrator is protected from rotation.",
            validate_shared_admin(),
        )

    def test_undesignated_shared_admin(self):
        self.create_admin(username="another-admin")
        self.assertIn(
            "Shared administrator is not designated for rotation.",
            validate_shared_admin(),
        )

    def test_unusable_password(self):
        self.create_admin(password=None)
        self.assertIn(
            "Shared administrator has no usable password.",
            validate_shared_admin(),
        )

    @override_settings(CODVERTS_CONNECTOR={
        **CONFIG,
        "enable_direct_password_reset": True,
        "reset_keys": {"reset": "cd" * 32},
    })
    def test_valid_rotation_enabled_admin(self):
        self.create_admin()
        self.assertEqual(validate_shared_admin(), [])

    @override_settings(CODVERTS_CONNECTOR={
        **CONFIG,
        "enable_direct_password_reset": True,
    })
    def test_missing_reset_credentials(self):
        self.create_admin()
        self.assertIn(
            "Password rotation operations are not enabled.",
            validate_shared_admin(),
        )

    def test_preflight_accepts_valid_shared_admin(self):
        from io import StringIO
        from django.core.management import call_command

        self.create_admin()
        output = StringIO()

        call_command(
            "check_codverts_connector",
            allow_legacy=django.VERSION[:4] == (4, 1, 5, 'final'),
            mount="/",
            shared_admin=True,
            stdout=output,
        )

        self.assertIn(
            "Shared administrator policy valid",
            output.getvalue(),
        )

    def test_preflight_rejects_missing_shared_admin(self):
        from io import StringIO
        from django.core.management import call_command
        from django.core.management.base import CommandError

        output = StringIO()

        with self.assertRaises(CommandError):
            call_command(
                "check_codverts_connector",
                allow_legacy=django.VERSION[:4] == (4, 1, 5, 'final'),
                mount="/",
                shared_admin=True,
                stdout=output,
            )

        self.assertIn(
            "Shared administrator not found",
            output.getvalue(),
        )

    def test_general_preflight_does_not_require_shared_admin(self):
        from io import StringIO
        from django.core.management import call_command

        call_command(
            "check_codverts_connector",
            allow_legacy=django.VERSION[:4] == (4, 1, 5, 'final'),
            mount="/",
            stdout=StringIO(),
        )
