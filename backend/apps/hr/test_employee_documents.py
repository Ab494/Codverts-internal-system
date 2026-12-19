from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import EmployeeProfile

from .models import EmployeeDocument, SensitiveAccessLog


class EmployeeDocumentTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hr = User.objects.create(email="hr@example.test")
        cls.clerk = User.objects.create(email="documents@example.test")
        hr_role = Role.objects.get(slug="hr")
        cls.hr.roles.add(hr_role)
        docs_role = Role.objects.create(name="Document editor")
        RolePermission.objects.create(role=docs_role, code="people.manage_documents")
        cls.clerk.roles.add(docs_role)
        cls.owner = User.objects.create(email="owner@example.test")
        cls.other = User.objects.create(email="another@example.test")
        cls.profile = EmployeeProfile.objects.create(user=cls.owner, employee_id="E-1")
        EmployeeProfile.objects.create(user=cls.other, employee_id="E-2")

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        settings = override_settings(HR_DOCUMENT_ROOT=self.root / "private", MEDIA_ROOT=self.root / "public")
        settings.enable()
        self.addCleanup(settings.disable)
        self.url = reverse("employee-documents-list")

    def upload(self, category="letter", visible=True):
        return self.client.post(self.url, {
            "employee": self.profile.pk, "category": category, "title": "Work document",
            "file": SimpleUploadedFile("letter.pdf", b"private document bytes"),
            "expires_on": "2027-05-20", "visible_to_employee": str(visible).lower(),
        }, format="multipart")

    def test_upload_stays_outside_public_media_and_requires_scope_to_download(self):
        self.client.force_authenticate(self.hr)
        result = self.upload(category="contract")
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["expires_on"], "2027-05-20")
        self.assertNotIn("file", result.data)
        item = EmployeeDocument.objects.get()
        self.assertTrue(Path(item.file.path).is_relative_to(self.root / "private"))
        self.assertEqual(Path(item.file.path).stat().st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            item.file.url

        hr_download = reverse("employee-documents-download", args=[item.pk])
        own_download = reverse("my-document-download", args=[item.pk])
        self.client.force_authenticate(self.clerk)
        self.assertEqual(self.client.get(self.url).data["count"], 0)
        self.assertEqual(self.client.get(hr_download).status_code, 404)
        self.assertEqual(self.upload(category="contract").status_code, 403)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(own_download).status_code, 404)
        self.client.force_authenticate(self.owner)
        response = self.client.get(own_download)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"private document bytes")
        self.assertTrue(response.headers["Content-Disposition"].startswith("attachment;"))
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        event = SensitiveAccessLog.objects.get()
        self.assertEqual((event.user_id, event.employee_id, event.kind), (self.owner.pk, self.profile.pk, "contract"))

    def test_hr_can_change_expiry_and_visibility_without_replacing_the_file(self):
        self.client.force_authenticate(self.clerk)
        result = self.upload(visible=False)
        self.assertEqual(result.status_code, 201, result.data)
        pk = result.data["id"]
        own_download = reverse("my-document-download", args=[pk])
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(reverse("my-documents")).data["count"], 0)
        self.assertEqual(self.client.get(own_download).status_code, 404)
        self.client.force_authenticate(self.clerk)
        result = self.client.patch(
            reverse("employee-documents-detail", args=[pk]),
            {"expires_on": None, "visible_to_employee": True}, format="json",
        )
        self.assertEqual(result.status_code, 200, result.data)
        self.assertIsNone(result.data["expires_on"])
        self.client.force_authenticate(self.owner)
        row, = self.client.get(reverse("my-documents")).data["results"]
        self.assertEqual(row["id"], pk)

    def test_file_is_deleted_after_the_document_is_deleted(self):
        self.client.force_authenticate(self.clerk)
        self.assertEqual(self.upload().status_code, 201)
        item = EmployeeDocument.objects.get()
        path = Path(item.file.path)
        with self.captureOnCommitCallbacks(execute=True):
            item.delete()
        self.assertFalse(path.exists())

    def test_employee_filter_preserves_document_category_permissions(self):
        self.client.force_authenticate(self.hr)
        letter = self.upload()
        self.assertEqual(letter.status_code, 201)
        self.assertEqual(self.upload(category="contract").status_code, 201)
        other = EmployeeProfile.objects.get(user=self.other)
        EmployeeDocument.objects.create(
            employee=other, category="letter", title="Other letter",
            file="employee-documents/other-fixture", original_name="other.pdf",
        )
        params = {"employee": self.profile.pk}
        self.assertEqual(self.client.get(self.url, params).data["count"], 2)
        self.client.force_authenticate(self.clerk)
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        row, = response.data["results"]
        self.assertEqual(row["id"], letter.data["id"])
        self.assertEqual(row["employee"], self.profile.pk)
        self.assertEqual(self.client.get(self.url, {**params, "category": "contract"}).data["count"], 0)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(self.url, params).status_code, 403)
