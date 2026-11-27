from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import Department, EmployeeProfile

from .models import EmployeePrivate, SensitiveAccessLog


class SelfServiceTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.employee = User.objects.create(email="employee@example.test", first_name="Amina")
        cls.manager = User.objects.create(email="manager@example.test", first_name="Rita")
        cls.unassigned = User.objects.create(email="unassigned@example.test")
        department = Department.objects.create(name="Delivery")
        cls.profile = EmployeeProfile.objects.create(
            user=cls.employee, supervisor=cls.manager, department=department, employee_id="E-001",
            national_id="legacy-123", job_title="Engineer",
        )
        cls.other_profile = EmployeeProfile.objects.create(user=cls.manager, employee_id="E-002")
        EmployeePrivate.objects.create(employee=cls.profile, national_id_last4="1234", bank_name="Private bank")

    def setUp(self):
        self.context_url = reverse("self-service-context")
        self.profile_url = reverse("self-service-profile")

    def test_anonymous_requests_are_rejected(self):
        for url in (self.context_url, self.profile_url):
            self.assertEqual(self.client.get(url).status_code, 401)

    def test_employee_profile_is_scoped_to_authenticated_account(self):
        self.client.force_authenticate(self.employee)
        response = self.client.get(self.profile_url, {"employee": self.other_profile.pk, "user": self.manager.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["employee_id"], "E-001")
        self.assertEqual(response.data["department_name"], "Delivery")
        self.assertEqual(response.data["supervisor_name"], "Rita")
        self.assertNotIn("national_id", response.data)
        self.assertNotIn("bank_name", response.data)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertFalse(SensitiveAccessLog.objects.exists())
        self.assertEqual(self.client.patch(self.profile_url, {"job_title": "Director"}).status_code, 405)

    def test_context_reports_ownership_and_direct_reports(self):
        self.client.force_authenticate(self.employee)
        response = self.client.get(self.context_url)
        self.assertEqual(response.data, {
            "has_profile": True, "is_manager": False, "can_hr": False, "can_payroll": False,
        })
        self.client.force_authenticate(self.manager)
        response = self.client.get(self.context_url)
        self.assertTrue(response.data["has_profile"])
        self.assertTrue(response.data["is_manager"])
        self.assertEqual(self.client.get(self.profile_url).data["employee_id"], "E-002")

    def test_no_profile_returns_404_even_with_people_permissions(self):
        role = Role.objects.create(name="HR and payroll")
        RolePermission.objects.create(role=role, code="people.hire")
        RolePermission.objects.create(role=role, code="payroll.access")
        self.unassigned.roles.add(role)
        self.client.force_authenticate(self.unassigned)
        response = self.client.get(self.context_url)
        self.assertEqual(response.data, {
            "has_profile": False, "is_manager": False, "can_hr": True, "can_payroll": True,
        })
        self.assertEqual(self.client.get(self.profile_url, {"id": self.profile.pk}).status_code, 404)
