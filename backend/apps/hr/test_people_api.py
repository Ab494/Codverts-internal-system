from datetime import date
from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import Department, EmployeeProfile

from .models import EmployeePrivate, EmploymentRecord, SensitiveAccessLog
from .test_models import TEST_KEY


@override_settings(SECRETS_ENCRYPTION_KEY=TEST_KEY)
class PeopleAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        user = User.objects.create(email="worker@example.test", first_name="Amina")
        cls.profile = EmployeeProfile.objects.create(
            user=user, employee_id="E-1", national_id="123456789", date_of_birth=date(1990, 1, 1)
        )
        cls.reader = cls.make_user("reader", "people.view_records")
        cls.revealer = cls.make_user("revealer", "people.view_records", "people.view_sensitive_ids")
        cls.administrator = User.objects.create(email="admin@example.test")
        administrator, _ = Role.objects.get_or_create(slug="administrator", defaults={"name": "Administrator"})
        cls.administrator.roles.add(administrator)
        private = EmployeePrivate(employee=cls.profile)
        private.set_secret("national_id", "123456789")
        private.set_secret("bank_account_number", "987654321")
        private.save()

    @staticmethod
    def make_user(name, *codes):
        user = User.objects.create(email=f"{name}@example.test")
        role = Role.objects.create(name=name)
        for code in codes:
            RolePermission.objects.create(role=role, code=code)
        user.roles.add(role)
        return user

    def url(self, action):
        return reverse(f"people-employee-{action}", args=[self.profile.pk])

    def test_directory_and_profile_are_filtered_and_exclude_protected_fields(self):
        self.client.force_authenticate(self.reader)
        response = self.client.get(reverse("people-employee-list"), {"search": "Amina"})
        self.assertEqual(response.status_code, 200)
        row, = response.data["results"]
        self.assertEqual(row["employee_id"], "E-1")
        detail = self.client.get(self.url("detail"))
        self.assertEqual(detail.status_code, 200)
        for payload in (row, detail.data):
            for name in ("national_id", "date_of_birth", "bank_account_number"):
                self.assertNotIn(name, payload)

    def test_directory_options_are_scoped_and_require_view_records(self):
        url = reverse("people-employee-directory-options")
        self.client.force_authenticate(self.profile.user)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_authenticate(self.reader)
        Department.objects.create(name="Unused")
        self.assertEqual(self.client.get(url).data["departments"], [])
        team = Department.objects.create(name="Engineering")
        self.profile.department = team
        self.profile.save(update_fields=["department"])
        response = self.client.get(url, {"search": "no-match"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {
            "departments": [{"id": team.pk, "name": team.name}],
            "statuses": dict(EmployeeProfile.EmploymentStatus.choices),
        })

    def test_directory_filters_combine(self):
        team = Department.objects.create(name="Engineering")
        self.profile.department = team
        self.profile.save(update_fields=["department"])
        url = reverse("people-employee-list")
        self.client.force_authenticate(self.reader)
        params = {"search": "Amina", "department": team.pk,
                  "employment_type": "full_time", "employment_status": "active"}
        self.assertEqual(self.client.get(url, params).data["count"], 1)
        other = Department.objects.create(name="Other")
        for field, value in [("department", other.pk), ("employment_status", "suspended"),
                             ("employment_type", "intern"), ("search", "no-match")]:
            with self.subTest(field=field):
                self.assertEqual(self.client.get(url, {**params, field: value}).data["count"], 0)

    def test_people_record_endpoints_require_view_permission(self):
        self.client.force_authenticate(self.profile.user)
        for url in (reverse("people-employee-list"), self.url("detail"),
                    self.url("employment-history"), self.url("private-details")):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_history_contains_only_the_employees_records_newest_first(self):
        for effective_from in (date(2025, 1, 1), date(2026, 1, 1)):
            EmploymentRecord.objects.create(
                employee=self.profile, effective_from=effective_from, reason="hired", note="Sensitive note"
            )
        other = EmployeeProfile.objects.create(user=self.reader, employee_id="E-2")
        EmploymentRecord.objects.create(employee=other, effective_from=date(2026, 2, 1), reason="hired")

        self.client.force_authenticate(self.reader)
        response = self.client.get(self.url("employment-history"))
        self.assertEqual(response.status_code, 200)
        rows = response.data["results"]
        self.assertEqual([row["effective_from"] for row in rows], ["2026-01-01", "2025-01-01"])
        self.assertTrue(all("note" not in row for row in rows))

    def test_private_details_stay_masked_even_for_authorized_revealers(self):
        for user in (self.reader, self.revealer):
            self.client.force_authenticate(user)
            response = self.client.get(self.url("private-details"))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["national_id"], "•••• 6789")
            self.assertEqual(response.data["bank_account_number"], "•••• 4321")
            self.assertEqual(response.data["kra_pin"], "")
        self.assertFalse(SensitiveAccessLog.objects.exists())

    def test_reveal_requires_an_explicit_grant_and_logs_only_metadata(self):
        for user in (self.reader, self.administrator):
            self.client.force_authenticate(user)
            response = self.client.post(self.url("reveal"), {"field": "bank_account_number"})
            self.assertEqual(response.status_code, 403)
        self.assertFalse(SensitiveAccessLog.objects.exists())

        self.client.force_authenticate(self.revealer)
        response = self.client.post(
            self.url("reveal"), {"field": "bank_account_number"}, REMOTE_ADDR="192.0.2.2"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"field": "bank_account_number", "value": "987654321"})
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        entry = SensitiveAccessLog.objects.get()
        self.assertEqual(entry.user_id, self.revealer.pk)
        self.assertEqual(entry.employee_id, self.profile.pk)
        self.assertEqual(entry.kind, "bank_account_number")
        self.assertEqual(entry.ip_address, "192.0.2.2")

    def test_missing_invalid_and_unreadable_identifiers_are_not_logged(self):
        self.client.force_authenticate(self.revealer)
        invalid = self.client.post(self.url("reveal"), {"field": "123456789"})
        self.assertEqual(invalid.status_code, 400)
        self.assertNotIn("123456789", str(invalid.data))
        self.assertEqual(self.client.post(self.url("reveal"), {"field": "sha_number"}).status_code, 404)
        with override_settings(SECRETS_ENCRYPTION_KEY=""), patch.dict(
            "os.environ", {"SECRETS_ENCRYPTION_KEY": ""}
        ):
            response = self.client.post(self.url("reveal"), {"field": "national_id"})
        self.assertEqual(response.status_code, 503)
        self.assertFalse(SensitiveAccessLog.objects.exists())

    def test_existing_profile_endpoint_uses_only_protected_data(self):
        self.client.force_authenticate(self.administrator)
        url = reverse("employee-profile-detail", args=[self.profile.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["national_id"], "•••• 6789")

        response = self.client.patch(url, {"national_id": "111111111"})
        self.assertEqual(response.status_code, 400)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.national_id, "123456789")
        self.profile.private.delete()
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["national_id"], "")
