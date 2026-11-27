from email.message import EmailMessage
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User

from .models import Applicant, ApplicantAttachment, Vacancy


class RecruitmentEmailTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hr = User.objects.create(email="reviewer@example.test")
        cls.other = User.objects.create(email="employee@example.test")
        role = Role.objects.create(name="Recruiter")
        RolePermission.objects.create(role=role, code="people.manage_recruitment")
        cls.hr.roles.add(role)
        cls.vacancy = Vacancy.objects.create(title="Finance Officer")

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        settings = override_settings(HR_DOCUMENT_ROOT=self.root / "private", MEDIA_ROOT=self.root / "public")
        settings.enable()
        self.addCleanup(settings.disable)
        self.url = reverse("applicants-import-email")

    def email(self, subject, *, msg_id=True, filename="CV.pdf"):
        message = EmailMessage()
        message["From"] = "Amina Example <applicant@example.test>"
        message["To"] = "recruitment@example.test"
        message["Subject"] = subject
        if msg_id:
            message["Message-ID"] = "<application-1@example.test>"
        message.set_content("I would like to apply.")
        message.add_attachment(b"sample CV bytes", maintype="application", subtype="pdf", filename=filename)
        return message.as_bytes()

    def upload(self, content):
        return self.client.post(self.url, {"file": SimpleUploadedFile("application.eml", content)}, format="multipart")

    def test_import_matches_vacancy_and_deduplicates_by_message_id(self):
        self.client.force_authenticate(self.hr)
        first = self.upload(self.email(f"Application for VAC-{self.vacancy.pk}"))
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual((first.data["name"], first.data["vacancy"], first.data["stage"], first.data["source"]),
                         ("Amina Example", self.vacancy.pk, "applied", "email"))
        self.assertEqual(first.data["email_message"], "I would like to apply.")
        second = self.upload(self.email("Different subject, same message ID"))
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(second.data["id"], first.data["id"])
        self.assertEqual(Applicant.objects.count(), 1)
        self.assertEqual(ApplicantAttachment.objects.count(), 1)
        self.assertNotIn("email_import_key", first.data)

    def test_unmatched_import_is_listed_and_can_be_assigned(self):
        self.client.force_authenticate(self.hr)
        content = self.email("Application with no reference", msg_id=False)
        first = self.upload(content)
        self.assertEqual(first.status_code, 201)
        self.assertIsNone(first.data["vacancy"])
        self.assertEqual(self.upload(content).status_code, 200)
        rows = self.client.get(reverse("applicants-list"), {"vacancy__isnull": "true"}).data["results"]
        self.assertEqual([item["id"] for item in rows], [first.data["id"]])
        update = self.client.patch(reverse("applicants-detail", args=[first.data["id"]]), {"vacancy": self.vacancy.pk})
        self.assertEqual(update.status_code, 200)
        self.assertEqual(update.data["vacancy"], self.vacancy.pk)

    def test_only_recruiters_can_import_or_download_private_attachments(self):
        self.assertEqual(self.upload(b"not an email").status_code, 401)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.upload(b"not an email").status_code, 403)
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.upload(b"not an email").status_code, 400)
        result = self.upload(self.email("Application"))
        attachment = ApplicantAttachment.objects.get()
        self.assertTrue(Path(attachment.file.path).is_relative_to(self.root / "private"))
        url = reverse("applicants-download-attachment", args=[result.data["id"], attachment.pk])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_authenticate(self.hr)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"sample CV bytes")
        self.assertTrue(response.headers["Content-Disposition"].startswith("attachment;"))
        self.assertIn("no-store", response.headers["Cache-Control"])
