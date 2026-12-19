from datetime import date, timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.audit.models import AuditLog
from apps.organization.models import EmployeeProfile

from .models import SensitiveAccessLog


class PersonalDetailsTests(APITestCase):
    @staticmethod
    def operator(name, *permissions):
        user = User.objects.create(email=f"{name}@example.test")
        role = Role.objects.create(name=f"Personal details {name}")
        for permission in permissions:
            RolePermission.objects.create(role=role, code=f"people.{permission}")
        user.roles.add(role)
        return user

    @classmethod
    def setUpTestData(cls):
        cls.reader = cls.operator("reader", "view_records", "view_personal_details")
        cls.editor = cls.operator("editor", "view_records", "manage_personal_details")
        cls.basic = cls.operator("basic", "view_records", "edit_records", "view_sensitive_ids")
        cls.no_records = cls.operator("limited", "view_personal_details", "manage_personal_details")
        cls.profile = EmployeeProfile.objects.create(
            user=User.objects.create(email="subject@example.test"), employee_id="TEST-01",
            date_of_birth=date(1995, 4, 10), emergency_contact_name="Sample contact",
            emergency_contact_phone="0700000000",
        )
        cls.other = EmployeeProfile.objects.create(user=cls.basic, employee_id="TEST-02")
        cls.url = reverse("people-employee-personal-details", args=[cls.profile.pk])

    def change(self, data):
        return self.client.patch(self.url, data, format="json")

    def test_anonymous_and_inactive_access_denied(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.reader.is_active = False
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertFalse(SensitiveAccessLog.objects.exists())

    def test_unrelated_permissions_and_missing_record_access_are_denied(self):
        for user in (self.basic, self.no_records, self.profile.user):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(self.url).status_code, 403)
            self.assertEqual(self.change({"date_of_birth": None}).status_code, 403)
        self.assertFalse(SensitiveAccessLog.objects.exists())

    def test_full_access_roles_do_not_implicitly_grant_personal_access(self):
        for slug in ("administrator", "super-admin"):
            role, _ = Role.objects.get_or_create(slug=slug, defaults={"name": slug})
            user = User.objects.create(email=f"{slug}@example.test")
            user.roles.add(role)
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(self.url).status_code, 403)
            self.assertEqual(self.change({"date_of_birth": None}).status_code, 403)

    def test_read_is_scoped_logged_and_not_cached(self):
        self.client.force_authenticate(self.reader)
        response = self.client.get(self.url, {"employee": self.other.pk})
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response.data, {
            "date_of_birth": "1995-04-10", "emergency_contact_name": "Sample contact",
            "emergency_contact_phone": "0700000000",
        })
        log = SensitiveAccessLog.objects.get()
        self.assertEqual((log.user_id, log.employee_id, log.kind),
                         (self.reader.pk, self.profile.pk, "personal_details"))
        self.assertEqual(self.change({"date_of_birth": None}).status_code, 403)

    def test_missing_employee_does_not_log_a_read(self):
        self.client.force_authenticate(self.reader)
        url = reverse("people-employee-personal-details", args=[0])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertFalse(SensitiveAccessLog.objects.exists())

    def test_update_returns_no_values_and_audit_masks_all_three_fields(self):
        self.client.force_authenticate(self.editor)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        payload = {
            "date_of_birth": "1994-01-02", "emergency_contact_name": "Updated contact",
            "emergency_contact_phone": "+254 700 000 001",
        }
        response = self.change(payload)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        self.assertIn("no-store", response["Cache-Control"])
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.date_of_birth, date(1994, 1, 2))
        self.assertEqual(self.profile.emergency_contact_phone, payload["emergency_contact_phone"])
        log = AuditLog.objects.get(model_label="organization.EmployeeProfile",
                                   object_id=str(self.profile.pk), action=AuditLog.Action.UPDATE)
        for field in payload:
            self.assertEqual(log.changes[field], {"old": "hidden", "new": "hidden"})
        self.assertFalse(SensitiveAccessLog.objects.exists())

    def test_patch_preserves_omitted_fields_and_can_clear_details(self):
        self.client.force_authenticate(self.editor)
        self.assertEqual(self.change({"emergency_contact_phone": "0711111111"}).status_code, 204)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.emergency_contact_name, "Sample contact")
        self.assertEqual(self.profile.emergency_contact_phone, "0711111111")
        self.other.refresh_from_db()
        self.assertEqual(self.other.emergency_contact_phone, "")
        self.assertEqual(self.change({
            "date_of_birth": None, "emergency_contact_name": "", "emergency_contact_phone": "",
        }).status_code, 204)
        self.profile.refresh_from_db()
        self.assertIsNone(self.profile.date_of_birth)
        self.assertEqual(self.profile.emergency_contact_name, "")
        self.assertEqual(self.profile.emergency_contact_phone, "")

    def test_invalid_or_unrelated_writes_fail_without_partial_changes(self):
        self.client.force_authenticate(self.editor)
        for data in (
            {}, {"date_of_birth": (timezone.localdate() + timedelta(days=1)).isoformat()},
            {"emergency_contact_phone": "invalid-private-value"}, {"emergency_contact_phone": 1234},
            {"emergency_contact_name": "X" * 121}, {"emergency_contact_phone": "1" * 31},
            {"employee": self.other.pk, "date_of_birth": None},
            {"job_title": "Changed", "emergency_contact_name": "Changed"},
        ):
            response = self.change(data)
            self.assertEqual(response.status_code, 400)
            self.assertNotIn(b"invalid-private-value", response.content)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.date_of_birth, date(1995, 4, 10))
        self.assertEqual(self.profile.emergency_contact_name, "Sample contact")
        self.assertEqual(self.profile.job_title, "")

    def test_shared_endpoints_still_exclude_personal_fields(self):
        self.client.force_authenticate(self.reader)
        directory = self.client.get(reverse("people-employee-list"))
        detail = self.client.get(reverse("people-employee-detail", args=[self.profile.pk]))
        self.assertEqual(directory.status_code, 200)
        self.assertEqual(detail.status_code, 200)
        for row in [detail.data, *directory.data["results"]]:
            for field in ("date_of_birth", "emergency_contact_name", "emergency_contact_phone"):
                self.assertNotIn(field, row)
        self.assertFalse(SensitiveAccessLog.objects.exists())
