from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.accounts.models import Role, RolePermission
from apps.hr.models import EmployeePrivate, EmploymentRecord, SensitiveAccessLog
from apps.organization.models import EmployeeProfile

from .models import AuditLog


class PeopleAuditTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(email="worker@example.test")
        cls.employee = EmployeeProfile.objects.create(user=cls.user, employee_id="E-1")

    def assert_masked_changes(self, instance, **values):
        for field, value in values.items():
            setattr(instance, field, value)
        instance.save(update_fields=values.keys())
        entry = AuditLog.objects.get(
            model_label=instance._meta.label,
            object_id=str(instance.pk),
            action=AuditLog.Action.UPDATE,
        )
        for field in values:
            self.assertEqual(entry.changes[field], {"old": "hidden", "new": "hidden"})

    def test_profile_identifiers_and_birth_date_are_masked(self):
        self.assert_masked_changes(
            self.employee, national_id="12345678", date_of_birth=date(1990, 1, 1)
        )

    def test_private_details_and_employment_notes_are_masked(self):
        private = EmployeePrivate.objects.create(employee=self.employee)
        self.assert_masked_changes(
            private, national_id_enc="test-ciphertext", national_id_last4="5678",
            national_id_hash="test-digest", bank_account_name="Account Holder",
        )
        record = EmploymentRecord.objects.create(
            employee=self.employee, effective_from=date(2026, 1, 1), reason="hired"
        )
        self.assert_masked_changes(record, note="Protected employment note")

    def test_direct_role_grant_creation_and_revocation_are_audited(self):
        role = Role.objects.create(name="Payroll reviewer")
        grant = RolePermission.objects.create(role=role, code="payroll.view_salaries")
        grant_id = grant.pk
        grant.delete()
        entries = AuditLog.objects.filter(model_label="accounts.RolePermission", object_id=str(grant_id))
        self.assertCountEqual(entries.values_list("action", flat=True), ["create", "delete"])
        for entry in entries:
            self.assertIn("payroll.view_salaries", entry.object_repr)

    def test_sensitive_access_log_records_metadata(self):
        entry = SensitiveAccessLog.objects.create(
            user=self.user, employee=self.employee, kind="national_id", ip_address="192.0.2.1"
        )
        entry.refresh_from_db()
        self.assertEqual(entry.user_id, self.user.pk)
        self.assertEqual(entry.employee_id, self.employee.pk)
        self.assertEqual(entry.kind, "national_id")
        self.assertEqual(entry.ip_address, "192.0.2.1")
        self.assertIsNotNone(entry.created_at)
