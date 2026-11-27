from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import EmployeeProfile

from .models import AttendanceRecord


class AttendanceTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.recorder = User.objects.create(email="attendance@example.test")
        role = Role.objects.create(name="Attendance editors")
        RolePermission.objects.create(role=role, code="people.manage_attendance")
        cls.recorder.roles.add(role)
        cls.worker = User.objects.create(email="worker@example.test", first_name="Amina", last_name="Example")
        cls.profile = EmployeeProfile.objects.create(user=cls.worker, employee_id="E-101")

    def setUp(self):
        self.url = reverse("attendance-list")
        self.payload = {
            "employee": self.profile.pk,
            "started_at": "2026-11-27T08:30:00",
            "ended_at": "2026-11-27T16:45:00",
        }

    def test_only_attendance_editors_can_access_records_or_employee_choices(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.client.force_authenticate(self.worker)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.get(reverse("attendance-employees")).status_code, 403)
        self.assertEqual(self.client.post(self.url, self.payload).status_code, 403)

    def test_record_and_correct_manual_hours(self):
        self.client.force_authenticate(self.recorder)
        result = self.client.post(self.url, {**self.payload, "source": "forged", "duration_seconds": 1})
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["duration_seconds"], 8 * 3600 + 15 * 60)
        self.assertEqual(result.data["source"], "manual")
        self.assertTrue(result.data["started_at"].endswith("+03:00"))
        url = reverse("attendance-detail", args=[result.data["id"]])
        corrected = self.client.put(url, {**self.payload, "ended_at": "2026-11-27T17:30:00"})
        self.assertEqual(corrected.status_code, 200, corrected.data)
        self.assertEqual(corrected.data["duration_seconds"], 9 * 3600)
        entry = AttendanceRecord.objects.get()
        self.assertEqual(entry.created_by, self.recorder)
        self.assertEqual(entry.updated_by, self.recorder)

    def test_validates_clock_order_and_prevents_overlapping_shifts(self):
        self.client.force_authenticate(self.recorder)
        response = self.client.post(self.url, {**self.payload, "ended_at": self.payload["started_at"]})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.post(self.url, self.payload).status_code, 201)
        self.assertEqual(self.client.post(self.url, self.payload).status_code, 400)
        result = self.client.post(self.url, {
            **self.payload, "started_at": self.payload["ended_at"], "ended_at": "2026-11-28T01:00:00",
        })
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["duration_seconds"], 8 * 3600 + 15 * 60)

    def test_search_by_employee_and_filter_by_nairobi_date(self):
        self.client.force_authenticate(self.recorder)
        self.client.post(self.url, {
            **self.payload, "started_at": "2026-11-27T00:30:00", "ended_at": "2026-11-27T02:45:00",
        })
        response = self.client.get(self.url, {"search": "Amina Example", "date": "2026-11-27"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(self.client.get(self.url, {"date": "2026-11-26"}).data["count"], 0)
        self.assertEqual(self.client.get(self.url, {"search": "unknown"}).data["count"], 0)
        people = self.client.get(reverse("attendance-employees")).data
        self.assertEqual(people, [{"id": self.profile.pk, "name": "Amina Example", "employee_id": "E-101"}])
