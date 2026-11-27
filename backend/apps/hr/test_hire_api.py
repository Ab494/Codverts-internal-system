from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.audit.models import AuditLog
from apps.organization.models import Department, EmployeeProfile

from .models import EmployeePrivate, EmploymentRecord, Position
from .test_models import TEST_KEY


@override_settings(SECRETS_ENCRYPTION_KEY=TEST_KEY)
class HireAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actor = User.objects.create(email="hiring@example.test")
        cls.role = Role.objects.create(name="Hiring team")
        RolePermission.objects.create(role=cls.role, code="people.hire")
        cls.actor.roles.add(cls.role)
        cls.account = User.objects.create(email="new@example.test", first_name="Amina", last_name="Example")
        cls.department = Department.objects.create(name="Delivery")
        cls.position = Position.objects.create(title="Engineer", department=cls.department)

    def setUp(self):
        self.url = reverse("people-employee-hire")
        self.client.force_authenticate(self.actor)
        self.payload = {
            "existing_user": self.account.pk,
            "employee_id": "E-456",
            "position": self.position.pk,
            "employment_type": "full_time",
            "date_hired": "2026-06-01",
            "private_details": {"national_id": "123456789", "bank_account_number": "987654321"},
        }

    def test_requires_hire_permission_for_options_and_create(self):
        self.client.force_authenticate(self.account)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, self.payload, format="json").status_code, 403)

    def test_options_distinguish_unassigned_accounts_and_supervisors(self):
        supervisor = User.objects.create(email="supervisor@example.test")
        EmployeeProfile.objects.create(user=supervisor, employee_id="E-101")
        inactive = User.objects.create(email="inactive@example.test", is_active=False)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        account_ids = {row["id"] for row in response.data["accounts"]}
        self.assertIn(self.account.pk, account_ids)
        self.assertNotIn(supervisor.pk, account_ids)
        self.assertNotIn(inactive.pk, account_ids)
        self.assertEqual([row["id"] for row in response.data["supervisors"]], [supervisor.pk])

    def test_hires_existing_account_with_encrypted_ids_and_employment_history(self):
        response = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        profile = EmployeeProfile.objects.get(user=self.account)
        self.assertEqual(profile.department, self.department)
        self.assertEqual(profile.job_title, "Engineer")
        self.assertEqual(profile.national_id, "")
        history = profile.employment_records.get()
        self.assertEqual(history.effective_from, profile.date_hired)
        self.assertEqual(history.position, self.position)
        self.assertEqual(history.reason, "hired")
        self.assertEqual(history.recorded_by, self.actor)
        self.assertEqual(profile.private.get_secret("national_id"), "123456789")
        self.assertEqual(profile.private.get_secret("bank_account_number"), "987654321")
        self.assertFalse(self.account.roles.exists())
        for value in ("123456789", "987654321"):
            self.assertNotIn(value, str(response.data))
            self.assertNotIn(value, str(list(AuditLog.objects.values("changes", "object_repr"))))
        self.assertEqual(self.client.post(self.url, self.payload, format="json").status_code, 400)
        self.assertEqual(EmploymentRecord.objects.count(), 1)

    def test_new_account_and_position_require_position_permission(self):
        self.payload.pop("existing_user")
        self.payload.pop("position")
        password = "Example-start-A96!"
        self.payload.update(new_account={
            "first_name": "Alex", "last_name": "Tester", "email": "alex@example.test", "password": password,
        }, position_title="Analyst", department=self.department.pk)
        response = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(email="alex@example.test").exists())
        RolePermission.objects.create(role=self.role, code="people.manage_positions")
        self.client.force_authenticate(User.objects.get(pk=self.actor.pk))

        response = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(email="alex@example.test")
        self.assertTrue(user.check_password(password))
        self.assertEqual(list(user.roles.values_list("slug", flat=True)), ["employee"])
        self.assertEqual(user.employee_profile.employment_records.get().position.title, "Analyst")
        self.assertNotIn(password, str(response.data))

    def test_duplicate_identifier_rolls_back_the_hire(self):
        other = User.objects.create(email="other@example.test")
        profile = EmployeeProfile.objects.create(user=other, employee_id="E-101")
        private = EmployeePrivate(employee=profile)
        private.set_secret("national_id", "123 456 789")
        private.save()
        response = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("123456789", str(response.data))
        self.assertFalse(EmployeeProfile.objects.filter(user=self.account).exists())
        self.assertFalse(EmploymentRecord.objects.exists())

    @override_settings(SECRETS_ENCRYPTION_KEY="")
    @patch.dict("os.environ", {"SECRETS_ENCRYPTION_KEY": ""})
    def test_missing_key_rolls_back_the_hire(self):
        response = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, 503)
        self.assertFalse(EmployeeProfile.objects.filter(user=self.account).exists())
        self.assertFalse(EmploymentRecord.objects.exists())
