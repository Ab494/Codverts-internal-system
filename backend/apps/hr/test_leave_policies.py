from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import EmployeeProfile

from .models import LeavePolicy, TimeOffRequest


class LeavePolicyTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hr = User.objects.create(email="policy-editor@example.test")
        role = Role.objects.create(name="Leave editor")
        RolePermission.objects.create(role=role, code="people.manage_leave_policy")
        cls.hr.roles.add(role)
        cls.employee = User.objects.create(email="employee@example.test")
        cls.profile = EmployeeProfile.objects.create(user=cls.employee, employee_id="E-1")
        today = timezone.localdate()
        cls.friday = today + timedelta(days=(4 - today.weekday()) % 7 + 7)
        cls.monday = cls.friday + timedelta(days=3)

    def test_hr_can_create_and_version_leave_rules(self):
        url = reverse("leave-types")
        payload = {"name": "Study leave", "rule": {
            "effective_from": self.friday, "day_count": "working", "employment_types": ["full_time"],
        }}
        self.client.force_authenticate(self.employee)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 403)
        self.client.force_authenticate(self.hr)
        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        code = response.data["code"]
        payload["rule"]["effective_from"] = self.monday
        payload["rule"]["day_count"] = "calendar"
        response = self.client.put(reverse("leave-type-update", args=[code]), payload, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([row["day_count"] for row in response.data["rules"]], ["calendar", "working"])

    def test_choices_and_request_enforce_policy_effective_on_start_date(self):
        starting = LeavePolicy.objects.create(
            leave_type_id="annual", effective_from=self.friday, day_count="working",
            employment_types=["full_time"],
        )
        self.client.force_authenticate(self.employee)
        options = reverse("time-off-types")
        before = self.client.get(options, {"start_date": self.friday - timedelta(days=1)}).data
        after = self.client.get(options, {"start_date": self.friday}).data
        self.assertEqual(next(row["day_count"] for row in before if row["code"] == "annual"), "calendar")
        self.assertEqual(next(row["day_count"] for row in after if row["code"] == "annual"), "working")
        request = {"start_date": self.friday, "end_date": self.monday, "leave_type": "annual", "days": 99}
        response = self.client.post(reverse("time-off-mine"), request, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["days"], 2)
        self.assertEqual(response.data["leave_type_name"], "Annual leave")
        starting.day_count = "calendar"
        starting.save(update_fields=["day_count"])
        self.assertEqual(TimeOffRequest.objects.get().days, 2)
        self.assertEqual(TimeOffRequest.objects.get().day_count, "working")

        self.profile.employment_type = "contractor"
        self.profile.save(update_fields=["employment_type"])
        options = self.client.get(options, {"start_date": self.friday}).data
        self.assertNotIn("annual", [row["code"] for row in options])
        self.assertIn("leave_type", self.client.post(reverse("time-off-mine"), request, format="json").data)

    def test_weekend_only_working_day_request_is_rejected(self):
        LeavePolicy.objects.create(leave_type_id="annual", effective_from=self.friday, day_count="working")
        self.client.force_authenticate(self.employee)
        saturday = self.friday + timedelta(days=1)
        response = self.client.post(reverse("time-off-mine"), {
            "start_date": saturday, "end_date": saturday, "leave_type": "annual",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("end_date", response.data)
