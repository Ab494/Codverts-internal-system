from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import EmployeeProfile

from .models import OnboardingTemplateTask


class OnboardingTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create(email="onboarding@example.test")
        role = Role.objects.create(name="Onboarding coordinator")
        RolePermission.objects.create(role=role, code="people.manage_onboarding")
        cls.manager.roles.add(role)
        cls.employee = User.objects.create(email="newhire@example.test")
        cls.profile = EmployeeProfile.objects.create(user=cls.employee, employee_id="E-1")
        other = User.objects.create(email="secondhire@example.test")
        cls.other_profile = EmployeeProfile.objects.create(user=other, employee_id="E-2")

    def test_employee_cannot_access_onboarding(self):
        self.client.force_authenticate(self.employee)
        for action in ("list", "templates", "employees"):
            self.assertEqual(self.client.get(reverse(f"onboarding-{action}")).status_code, 403)

    def test_assignment_copies_tasks_and_completion_is_scoped_to_checklist(self):
        self.client.force_authenticate(self.manager)
        templates = reverse("onboarding-templates")
        self.assertEqual(self.client.post(templates, {"name": "Empty", "tasks": []}, format="json").status_code, 400)
        response = self.client.post(templates, {"name": "New hire", "tasks": ["Set up email", "Meet the team"]}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        template_id = response.data["id"]
        url = reverse("onboarding-list")
        data = {"employee": self.profile.pk, "template": template_id}
        assignment = self.client.post(url, data, format="json")
        self.assertEqual(assignment.status_code, 201, assignment.data)
        self.assertEqual([task["title"] for task in assignment.data["tasks"]], ["Set up email", "Meet the team"])
        self.assertEqual(self.client.post(url, data, format="json").status_code, 400)

        OnboardingTemplateTask.objects.filter(template_id=template_id, position=1).update(title="Set up laptop")
        other_assignment = self.client.post(url, {**data, "employee": self.other_profile.pk}, format="json")
        self.assertEqual(other_assignment.status_code, 201, other_assignment.data)
        self.assertEqual(other_assignment.data["tasks"][0]["title"], "Set up laptop")
        task_id = assignment.data["tasks"][0]["id"]
        wrong_url = reverse("onboarding-task", args=[other_assignment.data["id"], task_id])
        self.assertEqual(self.client.patch(wrong_url, {"completed": True}, format="json").status_code, 404)

        task_url = reverse("onboarding-task", args=[assignment.data["id"], task_id])
        completed = self.client.patch(task_url, {"completed": True}, format="json")
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(completed.data["title"], "Set up email")
        self.assertIsNotNone(completed.data["completed_at"])
        reopened = self.client.patch(task_url, {"completed": False}, format="json")
        self.assertIsNone(reopened.data["completed_at"])
        self.assertEqual(self.client.get(url).data["count"], 2)
        self.assertEqual(self.client.get(reverse("onboarding-employees")).data, [])

    def test_template_details_report_required_completion_and_preserve_assigned_tasks(self):
        self.client.force_authenticate(self.manager)
        template = self.client.post(reverse("onboarding-templates"), {
            "name": "First week", "category": "General", "description": "First-week checklist",
            "items": [{"title": "Set up email", "required": True}, {"title": "Team lunch", "required": False}],
        }, format="json")
        self.assertEqual(template.status_code, 201, template.data)
        template_id = template.data["id"]
        detail_url = reverse("onboarding-template-detail", args=[template_id])
        assignment = self.client.post(reverse("onboarding-list"), {
            "employee": self.profile.pk, "template": template_id,
        }, format="json")
        self.assertEqual(assignment.status_code, 201, assignment.data)
        self.assertFalse(assignment.data["tasks"][1]["required"])
        task_url = reverse("onboarding-task", args=[assignment.data["id"], assignment.data["tasks"][0]["id"]])
        self.assertEqual(self.client.patch(task_url, {"completed": True}, format="json").status_code, 200)

        updated = self.client.patch(detail_url, {"items": [{"title": "Collect equipment"}]}, format="json")
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(updated.data["items"], [{"title": "Collect equipment", "required": True}])
        self.assertEqual(updated.data["assigned"], 1)
        self.assertEqual(updated.data["completed"], 1)
        self.assertEqual(updated.data["recent_assignments"][0]["done"], 1)
        self.assertEqual(updated.data["recent_assignments"][0]["tasks"], 2)
        self.assertEqual(self.client.patch(detail_url, {"items": [{"required": False}]}, format="json").status_code, 400)

    def test_summary_counts_overdue_and_completed_assignments(self):
        self.client.force_authenticate(self.manager)
        template = self.client.post(
            reverse("onboarding-templates"), {"name": "First day", "tasks": ["Set up email"]}, format="json",
        )
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        assignments = []
        for profile in (self.profile, self.other_profile):
            result = self.client.post(reverse("onboarding-list"), {
                "employee": profile.pk, "template": template.data["id"], "due_date": yesterday,
            }, format="json")
            self.assertEqual(result.status_code, 201, result.data)
            self.assertEqual(result.data["due_date"], yesterday)
            assignments.append(result.data)

        finished = assignments[0]
        self.client.patch(
            reverse("onboarding-task", args=[finished["id"], finished["tasks"][0]["id"]]),
            {"completed": True}, format="json",
        )
        summary = self.client.get(reverse("onboarding-summary"))
        self.assertEqual(summary.status_code, 200)
        self.assertEqual({key: summary.data[key] for key in ("active", "completed", "overdue", "templates", "total")},
                         {"active": 1, "completed": 1, "overdue": 1, "templates": 1, "total": 2})
