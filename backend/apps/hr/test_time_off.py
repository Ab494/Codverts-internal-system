from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import EmployeeProfile

from .models import TimeOffRequest


class TimeOffTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create(email="manager@example.test")
        cls.worker = User.objects.create(email="worker@example.test", first_name="Amina")
        cls.hr = User.objects.create(email="hr@example.test")
        role = Role.objects.create(name="Time off reviewers")
        RolePermission.objects.create(role=role, code="people.approve_time_off")
        cls.hr.roles.add(role)
        cls.worker_profile = EmployeeProfile.objects.create(
            user=cls.worker, employee_id="E-1", supervisor=cls.manager
        )
        cls.hr_profile = EmployeeProfile.objects.create(user=cls.hr, employee_id="E-2")
        cls.unassigned = User.objects.create(email="unassigned@example.test")
        cls.start = timezone.localdate() + timedelta(days=2)
        cls.end = cls.start + timedelta(days=2)

    def setUp(self):
        self.mine = reverse("time-off-mine")

    def request(self, profile):
        return TimeOffRequest.objects.create(employee=profile, start_date=self.start, end_date=self.end)

    def post_dates(self, start, end, **extra):
        return self.client.post(self.mine, {
            "start_date": start, "end_date": end, "leave_type": "annual", **extra,
        }, format="json")

    def queue(self, scope):
        return self.client.get(reverse("time-off-review", args=[scope]))

    def decide(self, scope, request, status="approved"):
        return self.client.post(reverse("time-off-decision", args=[scope, request.pk]), {"status": status})

    def test_employee_owns_the_request_and_only_sees_their_own(self):
        self.request(self.hr_profile)
        self.client.force_authenticate(self.worker)
        response = self.post_dates(
            self.start, self.end, employee=self.hr_profile.pk, status="approved", days=99,
            leave_type="compassionate", reason="Family commitment",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["days"], 3)
        request = TimeOffRequest.objects.get(employee=self.worker_profile)
        self.assertEqual(request.status, TimeOffRequest.Status.WAITING)
        self.assertEqual(request.leave_type, "compassionate")
        self.assertEqual(request.reason, "Family commitment")
        result = self.client.get(self.mine, {"employee": self.hr_profile.pk}).data
        self.assertEqual([row["id"] for row in result["results"]], [request.pk])

    def test_rejects_invalid_past_and_overlapping_dates(self):
        self.client.force_authenticate(self.worker)
        self.assertEqual(self.post_dates(self.end, self.start).status_code, 400)
        self.assertEqual(self.post_dates(timezone.localdate() - timedelta(days=1), self.end).status_code, 400)
        self.assertEqual(self.post_dates(self.start, self.end).status_code, 201)
        self.assertEqual(self.post_dates(self.end, self.end + timedelta(days=1)).status_code, 400)
        self.assertEqual(TimeOffRequest.objects.count(), 1)

    def test_history_search_and_pagination_remain_scoped_to_employee(self):
        first = self.request(self.worker_profile)
        first.leave_type = "annual"
        first.status = TimeOffRequest.Status.APPROVED
        first.save(update_fields=["leave_type", "status"])
        second = self.request(self.worker_profile)
        second.leave_type = "sick"
        second.save(update_fields=["leave_type"])
        TimeOffRequest.objects.create(
            employee=self.hr_profile, start_date=self.start, end_date=self.end, leave_type="annual",
        )
        self.client.force_authenticate(self.worker)
        for search in ("ANNUAL", "approved"):
            data = self.client.get(self.mine, {"search": search}).data
            self.assertEqual([row["id"] for row in data["results"]], [first.pk])
        data = self.client.get(self.mine, {"search": self.start.isoformat(), "page_size": 1}).data
        self.assertEqual(data["count"], 2)
        self.assertEqual([row["id"] for row in data["results"]], [second.pk])
        self.assertTrue(data["next"])
        data = self.client.get(self.mine, {"search": self.start.strftime("%d %b %Y")}).data
        self.assertEqual(data["count"], 2)

    def test_leave_type_is_required_and_reason_is_optional(self):
        self.client.force_authenticate(self.worker)
        dates = {"start_date": self.start, "end_date": self.start}
        self.assertEqual(self.client.post(self.mine, dates).status_code, 400)
        self.assertEqual(self.post_dates(self.start, self.start, leave_type="invalid").status_code, 400)
        self.assertEqual(self.post_dates(self.start, self.start, reason="x" * 501).status_code, 400)
        response = self.post_dates(self.start, self.start, leave_type="sick")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["days"], 1)
        self.assertEqual(response.data["reason"], "")

    def test_manager_queue_only_allows_direct_reports_and_one_decision(self):
        team_request = self.request(self.worker_profile)
        team_request.leave_type = "annual"
        team_request.reason = "Family commitment"
        team_request.save(update_fields=["leave_type", "reason"])
        other_request = self.request(self.hr_profile)
        indirect_user = User.objects.create(email="indirect@example.test")
        indirect = EmployeeProfile.objects.create(user=indirect_user, employee_id="E-3", supervisor=self.worker)
        indirect_request = self.request(indirect)
        self.client.force_authenticate(self.manager)
        row, = self.queue("team").data["results"]
        self.assertEqual(row["id"], team_request.pk)
        self.assertEqual((row["leave_type"], row["days"], row["reason"]), ("annual", 3, "Family commitment"))
        for item in (other_request, indirect_request):
            self.assertEqual(self.decide("team", item).status_code, 404)
        self.assertEqual(self.decide("team", team_request).status_code, 200)
        self.assertEqual(self.decide("team", team_request, "rejected").status_code, 400)
        team_request.refresh_from_db()
        self.assertEqual(team_request.decided_by, self.manager)
        self.assertIsNotNone(team_request.decided_at)
        self.assertEqual(team_request.status, TimeOffRequest.Status.APPROVED)
        self.assertEqual(self.queue("team").data["count"], 0)

    def test_hr_handles_unassigned_requests_and_cannot_decide_its_own(self):
        self_request = self.request(self.hr_profile)
        employee_request = self.request(self.worker_profile)
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.queue("hr").data["count"], 0)
        self.assertEqual(self.decide("hr", self_request).status_code, 404)
        self.assertEqual(self.decide("hr", employee_request).status_code, 404)

        self.worker_profile.supervisor = None
        self.worker_profile.save(update_fields=["supervisor"])
        self.assertEqual([row["id"] for row in self.queue("hr").data["results"]], [employee_request.pk])
        self.assertEqual(self.decide("hr", employee_request, "rejected").status_code, 200)
        self.client.force_authenticate(self.worker)
        self.assertEqual(self.client.get(self.mine).data["results"][0]["status"], "rejected")
        self.assertEqual(self.post_dates(self.start, self.end).status_code, 201)

    def test_no_profile_cannot_submit_and_nonreviewers_cannot_review(self):
        self.assertEqual(self.client.get(self.mine).status_code, 401)
        role = Role.objects.create(name="Leave policy editor")
        RolePermission.objects.create(role=role, code="people.manage_leave_policy")
        self.unassigned.roles.add(role)
        self.client.force_authenticate(self.unassigned)
        self.assertEqual(self.post_dates(self.start, self.end).status_code, 403)
        for scope in ("team", "hr"):
            self.assertEqual(self.queue(scope).status_code, 403)

    def test_administrator_needs_the_explicit_hr_approval_grant(self):
        administrator = Role.objects.get(slug="administrator")
        self.unassigned.roles.add(administrator)
        self.client.force_authenticate(self.unassigned)
        self.assertEqual(self.queue("hr").status_code, 403)

    def test_hr_history_retains_previous_decisions_after_reassignment(self):
        self.worker_profile.supervisor = None
        self.worker_profile.save(update_fields=["supervisor"])
        item = self.request(self.worker_profile)
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.decide("hr", item).status_code, 200)
        self.assertEqual(self.queue("hr").data["count"], 0)
        self.worker_profile.supervisor = self.manager
        self.worker_profile.save(update_fields=["supervisor"])
        unrelated = self.request(self.worker_profile)
        unrelated.status = TimeOffRequest.Status.REJECTED
        unrelated.decided_by = self.manager
        unrelated.save(update_fields=["status", "decided_by"])

        history_url = reverse("time-off-review", args=["hr"])
        result = self.client.get(history_url, {"view": "reviewed"})
        self.assertEqual(result.status_code, 200)
        row, = result.data["results"]
        self.assertEqual(row["id"], item.pk)
        self.assertEqual(row["status"], "approved")
        self.assertEqual(row["reviewed_by"], self.hr.email)
        self.assertIsNotNone(row["decided_at"])
        matching = self.client.get(history_url, {"view": "reviewed", "search": "Amina", "page_size": 1})
        self.assertEqual([row["id"] for row in matching.data["results"]], [item.pk])
        self.assertEqual(self.client.get(history_url, {"view": "reviewed", "search": "missing"}).data["count"], 0)

        self.client.force_authenticate(self.manager)
        self.assertEqual(self.client.get(history_url, {"view": "reviewed"}).status_code, 403)
