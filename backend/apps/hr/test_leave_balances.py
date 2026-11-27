from datetime import date
from unittest.mock import patch

from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import EmployeeProfile

from .models import LeavePolicy, TimeOffRequest


@patch("apps.hr.leave_balances.timezone.localdate", return_value=date(2027, 1, 2))
class LeaveBalanceTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.employee = User.objects.create(email="employee@example.test")
        other = User.objects.create(email="other@example.test")
        cls.profile = EmployeeProfile.objects.create(user=cls.employee, employee_id="E-1")
        cls.other_profile = EmployeeProfile.objects.create(user=other, employee_id="E-2")
        cls.rule = LeavePolicy.objects.create(
            leave_type_id="annual", effective_from=date(2027, 1, 1), day_count="working",
            annual_allowance_days=10, employment_types=["full_time"],
        )

    def setUp(self):
        self.url = reverse("time-off-balances")

    def test_current_year_balance_splits_cross_year_requests_by_saved_day_rule(self, _today):
        TimeOffRequest.objects.create(
            employee=self.profile, leave_type="annual", start_date=date(2026, 12, 31),
            end_date=date(2027, 1, 4), day_count="working", charged_days=3, status="approved",
        )
        for profile, status in (
            (self.profile, "waiting_for_approval"), (self.profile, "rejected"), (self.other_profile, "approved"),
        ):
            TimeOffRequest.objects.create(
                employee=profile, leave_type="annual", start_date=date(2027, 2, 1),
                end_date=date(2027, 2, 3), charged_days=3, status=status,
            )
        LeavePolicy.objects.create(
            leave_type_id="annual", effective_from=date(2027, 7, 1), day_count="calendar",
            annual_allowance_days=30,
        )

        self.client.force_authenticate(self.employee)
        response = self.client.get(self.url, {"employee": self.other_profile.pk, "year": 2026})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["year"], 2027)
        row, = response.data["balances"]
        self.assertEqual(row, {
            "code": "annual", "name": "Annual leave", "allowance": 10,
            "approved": 2, "pending": 3, "remaining": 8,
        })
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_zero_allowance_and_unconfigured_leave_are_distinct(self, _today):
        self.rule.annual_allowance_days = 0
        self.rule.save(update_fields=["annual_allowance_days"])
        for leave_type in ("annual", "sick"):
            TimeOffRequest.objects.create(
                employee=self.profile, leave_type=leave_type, start_date=date(2027, 1, 1),
                end_date=date(2027, 1, 1), status="approved",
            )
        self.client.force_authenticate(self.employee)
        annual, sick = self.client.get(self.url).data["balances"]
        self.assertEqual((annual["allowance"], annual["remaining"]), (0, -1))
        self.assertEqual((sick["allowance"], sick["approved"], sick["remaining"]), (None, 1, None))

    def test_policy_editor_can_set_yearly_allowance(self, _today):
        role = Role.objects.create(name="Leave rules editor")
        RolePermission.objects.create(role=role, code="people.manage_leave_policy")
        self.employee.roles.add(role)
        self.client.force_authenticate(self.employee)
        url = reverse("leave-type-update", args=["annual"])
        payload = {"name": "Annual leave", "rule": {
            "effective_from": "2027-01-01", "day_count": "working",
            "employment_types": ["full_time"], "annual_allowance_days": -1,
        }}
        self.assertEqual(self.client.put(url, payload, format="json").status_code, 400)
        payload["rule"]["annual_allowance_days"] = 14
        result = self.client.put(url, payload, format="json")
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["rules"][0]["annual_allowance_days"], 14)
        self.assertEqual(self.client.get(self.url).data["balances"][0]["remaining"], 14)

    def test_authenticated_account_needs_its_own_profile(self, _today):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.client.force_authenticate(User.objects.create(email="unassigned@example.test"))
        self.assertEqual(self.client.get(self.url, {"employee": self.profile.pk}).status_code, 404)
