from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.urls import reverse

from rest_framework.test import APITestCase

from apps.audit.models import AuditLog
from apps.clients.models import Client

from .account_management_models import (
    DeploymentAccountGrant,
    ManagedAdministratorEmail,
)
from .models import Deployment


class AdministratorEmailTests(APITestCase):
    password = "fixture-admin-password"

    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects

        cls.admin = users.create_user(
            email="registry-admin@example.test",
            password=cls.password,
            is_staff=True,
            is_superuser=True,
        )

        cls.operator = users.create_user(
            email="registry-operator@example.test",
            password=cls.password,
        )

        cls.outsider = users.create_user(
            email="registry-outsider@example.test",
            password=cls.password,
        )

        from .account_test_helpers import grant_account_permissions

        grant_account_permissions(cls.operator)
        grant_account_permissions(cls.outsider)

        client = Client.objects.create(name="Registry test client")

        deployment = Deployment.objects.create(
            client=client,
            environment_url="https://registry.example.test",
        )

        DeploymentAccountGrant.objects.create(
            deployment=deployment,
            user=cls.operator,
            can_request=True,
        )

        cls.default = ManagedAdministratorEmail.objects.get(
            email="codverts@gmail.com",
        )

        cls.secondary = ManagedAdministratorEmail.objects.create(
            email="secondary@example.test",
            label="Secondary administrator",
        )

        cls.inactive = ManagedAdministratorEmail.objects.create(
            email="inactive@example.test",
            is_active=False,
        )

    def setUp(self):
        self.client.force_authenticate(self.admin)
        self.url = reverse("administrator-email-list")

    def detail_url(self, entry):
        return reverse(
            "administrator-email-detail",
            args=[entry.pk],
        )

    def default_url(self, entry):
        return reverse(
            "administrator-email-set-default",
            args=[entry.pk],
        )

    def create_email(self, **values):
        return self.client.post(
            self.url,
            {
                "email": "new-admin@example.test",
                "current_password": self.password,
                **values,
            },
            format="json",
        )

    def test_seeded_default(self):
        self.assertTrue(self.default.is_active)
        self.assertTrue(self.default.is_default)
        self.assertEqual(
            ManagedAdministratorEmail.objects.filter(
                is_default=True,
            ).count(),
            1,
        )

    def test_administrator_lists_all_emails(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 3)

    def test_create_email(self):
        response = self.create_email(
            email="NEW-ADMIN@EXAMPLE.TEST",
            label="New administrator",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(
            response.data["email"],
            "new-admin@example.test",
        )
        self.assertNotIn("current_password", response.data)

    def test_invalid_email(self):
        response = self.create_email(email="invalid-email")
        self.assertEqual(response.status_code, 400)

    def test_duplicate_email_case_insensitive(self):
        response = self.create_email(
            email="CODVERTS@GMAIL.COM",
        )
        self.assertEqual(response.status_code, 400)

    def test_missing_password(self):
        response = self.client.post(
            self.url,
            {"email": "new@example.test"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_incorrect_password(self):
        response = self.create_email(
            current_password="incorrect-password",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            ManagedAdministratorEmail.objects.filter(
                email="new-admin@example.test",
            ).exists()
        )

    def test_update_email(self):
        response = self.client.patch(
            self.detail_url(self.secondary),
            {
                "email": "updated@example.test",
                "label": "Updated administrator",
                "current_password": self.password,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.secondary.refresh_from_db()
        self.assertEqual(
            self.secondary.email,
            "updated@example.test",
        )

    def test_update_requires_password(self):
        response = self.client.patch(
            self.detail_url(self.secondary),
            {"label": "Unauthorized change"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_deactivate_non_default(self):
        response = self.client.patch(
            self.detail_url(self.secondary),
            {
                "is_active": False,
                "current_password": self.password,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.secondary.refresh_from_db()
        self.assertFalse(self.secondary.is_active)

    def test_cannot_deactivate_default(self):
        response = self.client.patch(
            self.detail_url(self.default),
            {
                "is_active": False,
                "current_password": self.password,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.default.refresh_from_db()
        self.assertTrue(self.default.is_active)

    def test_change_default(self):
        response = self.client.post(
            self.default_url(self.secondary),
            {"current_password": self.password},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)

        self.default.refresh_from_db()
        self.secondary.refresh_from_db()

        self.assertFalse(self.default.is_default)
        self.assertTrue(self.secondary.is_default)

        self.assertEqual(
            ManagedAdministratorEmail.objects.filter(
                is_default=True,
            ).count(),
            1,
        )

    def test_inactive_cannot_be_default(self):
        response = self.client.post(
            self.default_url(self.inactive),
            {"current_password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_operator_lists_only_active_emails(self):
        self.client.force_authenticate(self.operator)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)
        self.assertTrue(
            all(entry["is_active"] for entry in response.data)
        )

    def test_outsider_cannot_list(self):
        self.client.force_authenticate(self.outsider)

        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    def test_operator_cannot_modify_registry(self):
        self.client.force_authenticate(self.operator)

        response = self.create_email()
        self.assertEqual(response.status_code, 403)

        response = self.client.patch(
            self.detail_url(self.secondary),
            {
                "label": "Unauthorized change",
                "current_password": self.password,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            self.default_url(self.secondary),
            {"current_password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_anonymous_access_rejected(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.url)
        self.assertIn(response.status_code, (401, 403))

    def test_permanent_deletion_not_supported(self):
        response = self.client.delete(
            self.detail_url(self.secondary),
        )
        self.assertEqual(response.status_code, 405)

    def test_create_audit_record(self):
        response = self.create_email()
        self.assertEqual(response.status_code, 201, response.data)

        audit = AuditLog.objects.get(
            model_label="systems.ManagedAdministratorEmail",
            object_id=str(response.data["id"]),
            action=AuditLog.Action.CREATE,
        )

        self.assertEqual(audit.actor_id, self.admin.pk)
        self.assertNotIn(self.password, str(audit.changes))
        self.assertNotIn("current_password", audit.changes)

    def test_update_audit_record(self):
        response = self.client.patch(
            self.detail_url(self.secondary),
            {
                "label": "Updated label",
                "current_password": self.password,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)

        audit = AuditLog.objects.get(
            model_label="systems.ManagedAdministratorEmail",
            object_id=str(self.secondary.pk),
            action=AuditLog.Action.UPDATE,
        )

        self.assertEqual(audit.actor_id, self.admin.pk)
        self.assertEqual(
            audit.changes["label"]["new"],
            "Updated label",
        )
        self.assertNotIn(self.password, str(audit.changes))

    def test_database_rejects_duplicate_email(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ManagedAdministratorEmail.objects.create(
                    email="CODVERTS@GMAIL.COM",
                )

    def test_database_rejects_multiple_defaults(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ManagedAdministratorEmail.objects.create(
                    email="another@example.test",
                    is_default=True,
                )

    def test_database_rejects_inactive_default(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.default.is_active = False
                self.default.save()


from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import connections
from django.test import TransactionTestCase
from rest_framework.test import APIClient


class AdministratorEmailConcurrencyTests(TransactionTestCase):

    def test_concurrent_default_changes(self):
        users = get_user_model().objects
        password = "fixture-concurrency-password"

        admins = [
            users.create_user(
                email=f"concurrent-admin-{index}@example.test",
                password=password,
                is_staff=True,
                is_superuser=True,
            )
            for index in range(2)
        ]

        entries = [
            ManagedAdministratorEmail.objects.create(
                email=f"concurrent-email-{index}@example.test",
            )
            for index in range(2)
        ]

        barrier = Barrier(2)

        def change_default(admin_id, entry_id):
            try:
                client = APIClient()
                admin = users.get(pk=admin_id)
                client.force_authenticate(admin)

                barrier.wait(timeout=15)

                response = client.post(
                    reverse(
                        "administrator-email-set-default",
                        args=[entry_id],
                    ),
                    {"current_password": password},
                    format="json",
                )

                return response.status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(
                    change_default, admin.pk, entry.pk,
                )
                for admin, entry in zip(admins, entries)
            ]

            results = [
                future.result(timeout=30)
                for future in futures
            ]

        self.assertEqual(results, [200, 200])

        defaults = ManagedAdministratorEmail.objects.filter(
            is_default=True,
        )

        self.assertEqual(defaults.count(), 1)
        self.assertTrue(defaults.get().is_active)
        self.assertIn(
            defaults.get().pk,
            [entry.pk for entry in entries],
        )
