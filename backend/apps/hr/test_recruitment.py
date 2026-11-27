from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import Department, EmployeeProfile

from .models import Applicant, Vacancy


class RecruitmentTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.recruiter = User.objects.create(email="recruiter@example.test")
        cls.employee = User.objects.create(email="employee@example.test")
        EmployeeProfile.objects.create(user=cls.employee, employee_id="E-1")
        role = Role.objects.create(name="Recruitment editor")
        RolePermission.objects.create(role=role, code="people.manage_recruitment")
        cls.recruiter.roles.add(role)
        cls.department = Department.objects.create(name="Engineering")

    def test_employee_cannot_access_recruitment_records(self):
        for url in (reverse("vacancies-list"), reverse("applicants-list"), reverse("vacancies-choices")):
            self.assertEqual(self.client.get(url).status_code, 401)
        self.client.force_authenticate(self.employee)
        for url in (reverse("vacancies-list"), reverse("applicants-list"), reverse("vacancies-departments")):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_vacancy_can_be_created_updated_and_filtered(self):
        self.client.force_authenticate(self.recruiter)
        url = reverse("vacancies-list")
        result = self.client.post(url, {
            "title": "Support engineer", "department": self.department.pk,
            "description": "Help customers use Codverts.", "status": "open",
        })
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["department_name"], "Engineering")
        pk = result.data["id"]
        change = self.client.patch(reverse("vacancies-detail", args=[pk]), {"status": "closed"})
        self.assertEqual(change.status_code, 200)
        self.assertEqual(self.client.get(url, {"status": "open"}).data["count"], 0)
        filtered = self.client.get(url, {"search": "Engineering", "status": "closed"}).data["results"]
        self.assertEqual([row["id"] for row in filtered], [pk])

    def test_applicant_stage_changes_are_kept_in_recruitment(self):
        self.client.force_authenticate(self.recruiter)
        vacancy = Vacancy.objects.create(title="Engineer")
        url = reverse("applicants-list")
        result = self.client.post(url, {
            "name": "Amina Example", "email": "amina@example.test", "vacancy": vacancy.pk,
            "notes": "Available in December.",
        })
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["stage"], "applied")
        detail = reverse("applicants-detail", args=[result.data["id"]])
        for stage in ("interview", "offer", "hired"):
            change = self.client.patch(detail, {"stage": stage})
            self.assertEqual(change.status_code, 200, change.data)
            self.assertEqual(change.data["stage"], stage)
        data = self.client.get(url, {"vacancy": vacancy.pk, "stage": "hired", "search": "Amina"}).data
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["notes"], "Available in December.")
        self.assertEqual(Applicant.objects.get().stage, "hired")
        self.assertFalse(User.objects.filter(email="amina@example.test").exists())
        self.assertEqual(EmployeeProfile.objects.count(), 1)
