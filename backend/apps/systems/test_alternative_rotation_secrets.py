from datetime import timedelta
from uuid import uuid4

from cryptography.fernet import Fernet
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from apps.projects.vault import SecretsUnavailable

from .account_management_models import AlternativeRotationTarget
from .alternative_rotation_secrets import (
    AlternativeRotationBindingError,
    decrypt_rotation_password,
    encrypt_rotation_password,
)


@override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key())
class AlternativeRotationSecretsTests(SimpleTestCase):
    password = "Synthetic-Fixture-Password!42"

    def target(self):
        return AlternativeRotationTarget(
            deployment_id=1,
            requester_id=2,
            idempotency_key=uuid4(),
            installation_id="fixture-pos",
            environment_url="https://pos.example.test",
            remote_id="42",
            administrator_email="admin@example.test",
            authorized_at=timezone.now(),
            reason="Scheduled administrator rotation",
        )

    def bound_target(self):
        target = self.target()

        target.encrypted_password = encrypt_rotation_password(
            target,
            self.password,
        )

        return target

    def test_password_encryption_and_decryption(self):
        target = self.bound_target()

        self.assertNotIn(
            self.password,
            target.encrypted_password,
        )

        self.assertEqual(
            decrypt_rotation_password(target),
            self.password,
        )

    def test_ciphertext_cannot_be_transferred(self):
        first = self.bound_target()
        second = self.target()

        second.encrypted_password = first.encrypted_password

        with self.assertRaises(AlternativeRotationBindingError):
            decrypt_rotation_password(second)

    def test_identity_changes_invalidate_password(self):
        changes = {
            "id": uuid4(),
            "deployment_id": 99,
            "requester_id": 99,
            "bulk_operation_id": uuid4(),
            "idempotency_key": uuid4(),
            "installation_id": "different-pos",
            "environment_url": "https://different.example.test",
            "remote_id": "99",
            "administrator_email": "other@example.test",
            "authorized_at": timezone.now() + timedelta(hours=1),
            "reason": "Different reason",
        }

        for field, value in changes.items():
            with self.subTest(field=field):
                target = self.bound_target()

                setattr(target, field, value)

                with self.assertRaises(
                    AlternativeRotationBindingError,
                ):
                    decrypt_rotation_password(target)

    def test_existing_password_cannot_be_replaced(self):
        target = self.bound_target()

        with self.assertRaises(AlternativeRotationBindingError):
            encrypt_rotation_password(
                target,
                "Different-Fixture-Password",
            )

    def test_saved_operation_cannot_receive_new_password(self):
        target = self.target()
        target._state.adding = False

        with self.assertRaises(AlternativeRotationBindingError):
            encrypt_rotation_password(
                target,
                self.password,
            )

    def test_invalid_passwords_rejected(self):
        for password in (
            "",
            None,
            123,
            "a" * 257,
            "abc" + chr(0),
            chr(0xD800),
        ):
            with self.subTest(password_type=type(password)):
                with self.assertRaises(
                    AlternativeRotationBindingError,
                ):
                    encrypt_rotation_password(
                        self.target(),
                        password,
                    )

    def test_missing_ciphertext_rejected(self):
        with self.assertRaises(AlternativeRotationBindingError):
            decrypt_rotation_password(self.target())

    def test_corrupted_ciphertext_rejected(self):
        target = self.bound_target()
        target.encrypted_password = "invalid-ciphertext"

        with self.assertRaises(SecretsUnavailable):
            decrypt_rotation_password(target)

    def test_wrong_encryption_key_rejected(self):
        target = self.bound_target()

        with override_settings(
            SECRETS_ENCRYPTION_KEY=Fernet.generate_key(),
        ):
            with self.assertRaises(SecretsUnavailable):
                decrypt_rotation_password(target)

    def test_execution_state_changes_preserve_binding(self):
        target = self.bound_target()

        target.state = AlternativeRotationTarget.State.CHECKING
        target.lease_token = uuid4()
        target.submitted_at = timezone.now()
        target.checked_at = timezone.now()

        self.assertEqual(
            decrypt_rotation_password(target),
            self.password,
        )

    def test_equivalent_timezone_preserves_binding(self):
        from datetime import timezone as datetime_timezone

        target = self.bound_target()

        target.authorized_at = target.authorized_at.astimezone(
            datetime_timezone(timedelta(hours=3)),
        )

        self.assertEqual(
            decrypt_rotation_password(target),
            self.password,
        )
