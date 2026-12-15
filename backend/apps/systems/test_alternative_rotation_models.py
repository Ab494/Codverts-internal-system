from uuid import uuid4

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.clients.models import Client

from .models import Deployment
from .account_management_models import AlternativeRotationTarget
from .alternative_rotation_secrets import (
    AlternativeRotationBindingError,
    encrypt_rotation_password,
    decrypt_rotation_password,
)


@override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key())
class AlternativeRotationModelTests(TestCase):
    password = "Synthetic-Fixture-Password!42"

    @classmethod
    def setUpTestData(cls):
        cls.operator = get_user_model().objects.create_user(
            email="rotation@example.test",
            password="fixture-password",
        )

        client = Client.objects.create(name="Rotation fixture")

        cls.deployment = Deployment.objects.create(
            client=client,
            environment_url="https://first.example.test",
            status=Deployment.Status.ACTIVE,
        )

        cls.other = Deployment.objects.create(
            client=client,
            environment_url="https://second.example.test",
            status=Deployment.Status.ACTIVE,
        )

    def create_target(self, **overrides):
        values = {
            "deployment": self.deployment,
            "requester": self.operator,
            "idempotency_key": uuid4(),
            "installation_id": "fixture-pos",
            "environment_url": self.deployment.environment_url,
            "remote_id": "42",
            "administrator_email": "admin@example.test",
            "authorized_at": timezone.now(),
            "reason": "Scheduled rotation",
        }

        values.update(overrides)

        target = AlternativeRotationTarget(**values)

        target.encrypted_password = encrypt_rotation_password(
            target, self.password,
        )

        target.save(force_insert=True)

        return target

    def test_password_binding_survives_database_reload(self):
        target = self.create_target()

        target.refresh_from_db()

        self.assertEqual(
            decrypt_rotation_password(target),
            self.password,
        )

        self.assertNotIn(
            self.password,
            target.encrypted_password,
        )

    def test_duplicate_active_remote_account_rejected(self):
        self.create_target()

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_target(
                administrator_email="other@example.test",
            )

    def test_duplicate_active_email_rejected_case_insensitively(self):
        self.create_target()

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_target(
                remote_id="99",
                administrator_email="ADMIN@EXAMPLE.TEST",
            )

    def test_shared_administrator_rejected(self):
        for email in (
            "codverts@gmail.com",
            "CODVERTS@GMAIL.COM",
        ):
            with self.subTest(email=email):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    self.create_target(administrator_email=email)

    def test_empty_identity_rejected(self):
        for field in (
            "installation_id",
            "environment_url",
            "remote_id",
            "administrator_email",
        ):
            with self.subTest(field=field):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    self.create_target(**{field: ""})

    def test_same_account_allowed_on_different_deployments(self):
        self.create_target()

        self.create_target(
            deployment=self.other,
            environment_url=self.other.environment_url,
        )

        self.assertEqual(
            AlternativeRotationTarget.objects.count(), 2,
        )

    def test_completed_operation_allows_new_rotation(self):
        target = self.create_target()

        target.state = AlternativeRotationTarget.State.CHANGED
        target.save(update_fields=["state"])

        self.create_target()

        self.assertEqual(
            AlternativeRotationTarget.objects.count(), 2,
        )

    def test_uncertain_operation_blocks_new_rotation(self):
        self.create_target(
            state=AlternativeRotationTarget.State.UNCERTAIN,
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_target()

    def test_duplicate_idempotency_key_rejected(self):
        target = self.create_target()

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_target(
                idempotency_key=target.idempotency_key,
                remote_id="99",
                administrator_email="other@example.test",
            )

    def test_database_identity_tampering_detected(self):
        target = self.create_target()

        AlternativeRotationTarget.objects.filter(
            pk=target.pk,
        ).update(remote_id="99")

        target.refresh_from_db()

        with self.assertRaises(AlternativeRotationBindingError):
            decrypt_rotation_password(target)

    def test_database_ciphertext_substitution_detected(self):
        first = self.create_target()

        second = self.create_target(
            remote_id="99",
            administrator_email="other@example.test",
        )

        AlternativeRotationTarget.objects.filter(
            pk=second.pk,
        ).update(encrypted_password=first.encrypted_password)

        second.refresh_from_db()

        with self.assertRaises(AlternativeRotationBindingError):
            decrypt_rotation_password(second)
