from datetime import timedelta
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import Department, EmployeeProfile

from .models import ExitCase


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


    def test_case_details_documents_clearance_and_reopening_keep_history(self):
        self.client.force_authenticate(self.coordinator)
        template = self.client.post(reverse("offboarding-templates"), {
            "name": "IT exit", "items": [
                {"title": "Return laptop", "group": "it", "required": True},
                {"title": "Exit meeting", "group": "hr", "required": False},
            ],
        }, format="json")
        self.assertEqual(template.status_code, 201, template.data)
        case = self.client.post(reverse("offboarding-list"), {
            "employee": self.profile.pk, "template": template.data["id"],
            "last_working_day": "2026-12-20", "reason": "Resigned",
        }, format="json")
        self.assertEqual(case.status_code, 201, case.data)
        case_id = case.data["id"]
        detail = reverse("offboarding-detail", args=[case_id])
        task = reverse("offboarding-task", args=[case_id, case.data["tasks"][0]["id"]])
        transition = reverse("offboarding-transition", args=[case_id])
        documents = reverse("offboarding-documents", args=[case_id])

        change = self.client.patch(task, {
            "owner": self.profile.pk, "due_date": "2026-12-18", "notes": "Include charger.", "completed": True,
        }, format="json")
        self.assertEqual(change.status_code, 200, change.data)
        self.assertEqual(change.data["group"], "it")
        self.assertEqual(change.data["owner"], self.profile.pk)
        self.assertEqual(change.data["due_date"], "2026-12-18")

        with TemporaryDirectory() as private_root, override_settings(HR_DOCUMENT_ROOT=private_root):
            uploaded = self.client.post(documents, {"file": SimpleUploadedFile("exit.txt", b"exit record")}, format="multipart")
            self.assertEqual(uploaded.status_code, 201, uploaded.data)
            document_url = reverse("offboarding-download", args=[case_id, uploaded.data["id"]])
            response = self.client.get(document_url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), b"exit record")
            clearance = self.client.patch(transition, {"status": "completed", "note": "All required items returned."}, format="json")
            self.assertEqual(clearance.status_code, 200, clearance.data)
            self.assertEqual(self.client.patch(task, {"notes": "Locked"}, format="json").status_code, 400)
            self.assertEqual(self.client.post(documents, {"file": SimpleUploadedFile("locked.txt", b"locked")}, format="multipart").status_code, 400)
            self.assertEqual(self.client.patch(transition, {"status": "open"}, format="json").status_code, 400)

            self.client.force_authenticate(self.employee)
            self.assertEqual(self.client.get(detail).status_code, 403)
            self.assertEqual(self.client.get(document_url).status_code, 403)
            self.assertEqual(self.client.patch(transition, {"status": "open", "note": "Correction"}, format="json").status_code, 403)

            self.client.force_authenticate(self.coordinator)
            reopened = self.client.patch(transition, {"status": "open", "note": "Follow-up requested."}, format="json")
            self.assertEqual(reopened.status_code, 200, reopened.data)
            self.assertEqual(self.client.patch(task, {"completed": False}, format="json").status_code, 200)
            history = self.client.get(detail)
            self.assertEqual(history.status_code, 200, history.data)
            self.assertEqual(history.data["employee_id"], self.profile.employee_id)
            self.assertEqual(history.data["documents"][0]["original_name"], "exit.txt")
            self.assertEqual(
                [event["action"] for event in history.data["events"]],
                ["task_reopened", "reopened", "hr_cleared", "document_added", "task_completed", "task_updated", "opened"],
            )
            self.assertEqual(self.client.get(reverse("offboarding-report")).data["open"], 1)
            self.assertTrue(EmployeeProfile.objects.filter(pk=self.profile.pk).exists())

    def test_register_filters_and_summary_use_all_exit_cases(self):
        self.client.force_authenticate(self.coordinator)
        finance = Department.objects.create(name="Finance")
        self.profile.department = finance
        self.profile.save(update_fields=["department"])
        self.employee.first_name = "Ada"
        self.employee.last_name = "Example"
        self.employee.save(update_fields=["first_name", "last_name"])
        today = timezone.localdate()
        yesterday = today - timedelta(days=1)
        template = self.client.post(reverse("offboarding-templates"), {
            "name": "Register test", "tasks": ["Return equipment"],
        }, format="json")
        url = reverse("offboarding-list")
        current = self.client.post(url, {
            "employee": self.profile.pk, "template": template.data["id"], "last_working_day": yesterday.isoformat(),
        }, format="json")
        self.assertEqual(current.status_code, 201, current.data)
        self.client.patch(
            reverse("offboarding-task", args=[current.data["id"], current.data["tasks"][0]["id"]]),
            {"completed": True}, format="json",
        )
        ExitCase.objects.bulk_create(
            ExitCase(employee=self.profile, last_working_day=today, status=ExitCase.Status.COMPLETED)
            for _ in range(26)
        )
        summary = self.client.get(reverse("offboarding-summary"))
        self.assertEqual(summary.status_code, 200, summary.data)
        self.assertEqual({key: summary.data[key] for key in ("active", "awaiting_clearance", "completed", "overdue")},
                         {"active": 1, "awaiting_clearance": 1, "completed": 26, "overdue": 1})

        filters = {"search": "Ada Example", "department": finance.pk, "date_from": yesterday.isoformat(),
                   "date_to": yesterday.isoformat(), "status": "awaiting_clearance"}
        result = self.client.get(url, filters)
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual([row["id"] for row in result.data["results"]], [current.data["id"]])
        self.assertEqual(self.client.get(url, {"status": "overdue", "period": "last_3_months"}).data["count"], 1)
        self.assertEqual(self.client.get(url, {"status": "overdue", "period": "next_30_days"}).data["count"], 0)
        second_page = self.client.get(url, {"status": "completed", "page": 2})
        self.assertEqual(second_page.data["count"], 26)
        self.assertEqual(len(second_page.data["results"]), 1)
        self.assertEqual(self.client.get(url, {"date_from": today.isoformat(), "date_to": yesterday.isoformat()}).status_code, 400)
        self.assertEqual(self.client.get(reverse("offboarding-departments")).data, [{"id": finance.pk, "name": "Finance"}])

    def test_template_register_edit_duplicate_and_archive_preserve_assignments(self):
        self.client.force_authenticate(self.coordinator)
        options = reverse("offboarding-templates")
        template = self.client.post(options, {
            "name": "Standard exit", "items": [{"title": "Return laptop", "group": "it", "required": True}],
        }, format="json")
        self.assertEqual(template.status_code, 201, template.data)
        template_id = template.data["id"]
        case_data = {"employee": self.profile.pk, "template": template_id, "last_working_day": "2026-12-20"}
        case = self.client.post(reverse("offboarding-list"), case_data, format="json")
        self.assertEqual(case.status_code, 201, case.data)

        register = reverse("offboarding-template-register")
        listing = self.client.get(register, {"search": "standard", "status": "active"})
        self.assertEqual(listing.status_code, 200, listing.data)
        row = listing.data["results"][0]
        self.assertEqual((row["assigned"], row["task_count"]), (1, 1))
        self.assertTrue(row["updated_at"])

        detail = reverse("offboarding-template-detail", args=[template_id])
        updated = self.client.patch(detail, {
            "name": "Updated exit", "items": [{"title": "Close payroll", "group": "finance", "required": False}],
        }, format="json")
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(updated.data["items"][0]["title"], "Close payroll")
        case_url = reverse("offboarding-detail", args=[case.data["id"]])
        assignment = self.client.get(case_url)
        self.assertEqual(assignment.data["tasks"][0]["title"], "Return laptop")
        self.assertEqual(assignment.data["tasks"][0]["group"], "it")

        copy = self.client.post(reverse("offboarding-template-duplicate", args=[template_id]), {
            "name": "Exit copy",
        }, format="json")
        self.assertEqual(copy.status_code, 201, copy.data)
        copy_details = self.client.get(reverse("offboarding-template-detail", args=[copy.data["id"]]))
        self.assertEqual(copy_details.data["items"], updated.data["items"])
        self.assertEqual(copy_details.data["assigned"], 0)

        archive = reverse("offboarding-template-archive", args=[template_id])
        self.assertEqual(self.client.post(archive).status_code, 204)
        self.assertEqual(self.client.post(archive).status_code, 204)
        self.assertEqual(self.client.patch(detail, {"name": "Archived edit"}, format="json").status_code, 400)
        self.assertEqual([row["id"] for row in self.client.get(options).data], [copy.data["id"]])
        archived = self.client.get(register, {"status": "archived"}).data["results"]
        self.assertEqual([(row["id"], row["assigned"], row["is_active"]) for row in archived], [(template_id, 1, False)])
        self.assertEqual(self.client.post(reverse("offboarding-list"), case_data, format="json").status_code, 400)
        self.assertEqual(self.client.get(case_url).data["tasks"][0]["title"], "Return laptop")

        self.client.force_authenticate(self.employee)
        self.assertEqual(self.client.get(register).status_code, 403)
        self.assertEqual(self.client.get(detail).status_code, 403)
        self.assertEqual(self.client.post(archive).status_code, 403)
