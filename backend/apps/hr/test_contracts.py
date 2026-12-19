from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import EmployeeProfile

from .models import EmployeeDocument, EmploymentContract


class ContractTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hr = User.objects.create(email="manager@example.test")
        cls.reader = User.objects.create(email="reader@example.test")
        cls.clerk = User.objects.create(email="document-clerk@example.test")
        for user, name, code in (
            (cls.hr, "Contract editor", "people.manage_contracts"),
            (cls.reader, "Contract reader", "people.view_contracts"),
            (cls.clerk, "Document editor", "people.manage_documents"),
        ):
            role = Role.objects.create(name=name)
            RolePermission.objects.create(role=role, code=code)
            user.roles.add(role)
        staff = User.objects.create(email="staff@example.test", first_name="Amina", last_name="Example")
        cls.employee = EmployeeProfile.objects.create(user=staff, employee_id="E-101")
        other_user = User.objects.create(email="other@example.test")
        cls.other = EmployeeProfile.objects.create(user=other_user, employee_id="E-102")
        cls.document = EmployeeDocument.objects.create(
            employee=cls.employee, category="contract", title="Signed agreement",
            file="employee-documents/contract-fixture", original_name="signed.pdf",
        )
        cls.today = timezone.localdate()

    def setUp(self):
        self.url = reverse("employment-contracts-list")
        self.payload = {
            "employee": self.employee.pk, "kind": "fixed_term",
            "start_date": self.today, "end_date": self.today + timedelta(days=15),
            "signed_document": self.document.pk,
        }

    def test_contract_register_requires_contract_permissions(self):
        self.client.force_authenticate(self.clerk)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.post(self.url, self.payload).status_code, 403)

    def test_manager_links_only_contract_documents_for_the_same_employee(self):
        self.client.force_authenticate(self.hr)
        wrong = self.client.post(self.url, {**self.payload, "employee": self.other.pk})
        self.assertEqual(wrong.status_code, 400)
        self.assertIn("signed_document", wrong.data)
        letter = EmployeeDocument.objects.create(
            employee=self.employee, category="letter", title="Letter",
            file="employee-documents/letter-fixture", original_name="letter.pdf",
        )
        self.assertEqual(self.client.post(self.url, {**self.payload, "signed_document": letter.pk}).status_code, 400)
        options = self.client.get(reverse("employment-contracts-signed-documents"), {"employee": self.employee.pk})
        self.assertEqual(options.data, [{"id": self.document.pk, "title": "Signed agreement"}])
        result = self.client.post(self.url, self.payload)
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["status"], "active")
        self.assertEqual(result.data["signed_document_title"], "Signed agreement")
        detail = reverse("employment-contracts-detail", args=[result.data["id"]])
        self.assertEqual(self.client.patch(detail, {"employee": self.other.pk}).status_code, 400)
        self.assertEqual(self.client.patch(detail, {"signed_document": None}, format="json").status_code, 200)

    def test_expiry_filter_and_date_validation(self):
        self.client.force_authenticate(self.hr)
        past = self.today - timedelta(days=15)
        self.assertEqual(self.client.post(self.url, {**self.payload, "end_date": past}).status_code, 400)
        active = self.client.post(self.url, self.payload)
        self.assertEqual(active.status_code, 201)
        EmploymentContract.objects.create(
            employee=self.employee, kind="permanent", start_date=past,
        )
        expired = EmploymentContract.objects.create(
            employee=self.employee, kind="fixed_term", start_date=past, end_date=self.today - timedelta(days=1),
        )
        scheduled = EmploymentContract.objects.create(
            employee=self.employee, kind="internship", start_date=self.today + timedelta(days=1),
        )
        for status, pk in (("ending_soon", active.data["id"]), ("expired", expired.pk), ("scheduled", scheduled.pk)):
            result = self.client.get(self.url, {"status": status, "search": "Amina Example"})
            self.assertEqual([row["id"] for row in result.data["results"]], [pk])

    def test_employee_filter_limits_contracts_before_status_and_search(self):
        target = EmploymentContract.objects.create(
            employee=self.employee, kind="fixed_term", start_date=self.today,
            end_date=self.today + timedelta(days=7), signed_document=self.document,
        )
        other = EmploymentContract.objects.create(
            employee=self.other, kind="fixed_term", start_date=self.today,
            end_date=self.today + timedelta(days=7),
        )
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.get(self.url).data["count"], 2)
        for employee, contract in ((self.employee, target), (self.other, other)):
            with self.subTest(employee=employee.pk):
                params = {"employee": employee.pk, "status": "ending_soon"}
                response = self.client.get(self.url, params)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["count"], 1)
                row, = response.data["results"]
                self.assertEqual(row["id"], contract.pk)
                self.assertEqual(row["employee"], employee.pk)
                self.assertEqual(row["signed_document"], contract.signed_document_id)
        params = {"employee": self.other.pk, "search": "Amina"}
        self.assertEqual(self.client.get(self.url, params).data["count"], 0)
        self.assertEqual(self.client.get(self.url, {"employee": "invalid"}).status_code, 400)
        self.client.force_authenticate(self.clerk)
        self.assertEqual(self.client.get(self.url, {"employee": self.employee.pk}).status_code, 403)
