from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import EmployeeProfile


class OffboardingTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.coordinator = User.objects.create(email="offboarding@example.test")
        role = Role.objects.create(name="Offboarding coordinator")
        RolePermission.objects.create(role=role, code="people.manage_offboarding")
        cls.coordinator.roles.add(role)
        cls.employee = User.objects.create(email="leaver@example.test")
        cls.profile = EmployeeProfile.objects.create(user=cls.employee, employee_id="E-001")

    def test_employee_cannot_access_exit_cases(self):
        self.client.force_authenticate(self.employee)
        for action in ("list", "templates", "employees"):
            self.assertEqual(self.client.get(reverse(f"offboarding-{action}")).status_code, 403)

    def test_exit_case_copies_tasks_and_requires_completion(self):
        self.client.force_authenticate(self.coordinator)
        template = self.client.post(reverse("offboarding-templates"), {
            "name": "Standard exit", "tasks": ["Return equipment", "Remove system access"],
        }, format="json")
        self.assertEqual(template.status_code, 201, template.data)
        case_url = reverse("offboarding-list")
        data = {
            "employee": self.profile.pk, "template": template.data["id"],
            "last_working_day": "2026-12-20", "reason": "Resigned",
        }
        case = self.client.post(case_url, data, format="json")
        self.assertEqual(case.status_code, 201, case.data)
        self.assertEqual([task["title"] for task in case.data["tasks"]], ["Return equipment", "Remove system access"])
        self.assertEqual(self.client.post(case_url, data, format="json").status_code, 400)
        self.assertEqual(self.client.get(reverse("offboarding-employees")).data, [])
        transition = reverse("offboarding-transition", args=[case.data["id"]])
        self.assertEqual(self.client.patch(transition, {"status": "completed"}, format="json").status_code, 400)
        for task in case.data["tasks"]:
            task_url = reverse("offboarding-task", args=[case.data["id"], task["id"]])
            self.assertEqual(self.client.patch(task_url, {"completed": True}, format="json").status_code, 200)
        result = self.client.patch(transition, {"status": "completed"}, format="json")
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["status"], "completed")
        self.assertEqual(self.client.patch(task_url, {"completed": False}, format="json").status_code, 400)
        self.assertEqual(self.client.post(case_url, data, format="json").status_code, 201)
