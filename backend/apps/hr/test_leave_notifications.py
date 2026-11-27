from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.organization.models import EmployeeProfile

from .models import LeaveNotification, TimeOffRequest


class LeaveNotificationTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create(email="manager@example.test")
        cls.hr = User.objects.create(email="reviewer@example.test")
        cls.other_hr = User.objects.create(email="other-hr@example.test")
        cls.worker = User.objects.create(email="worker@example.test")
        hr_role = Role.objects.get(slug="hr")
        cls.hr.roles.add(hr_role)
        cls.other_hr.roles.add(hr_role)
        cls.profile = EmployeeProfile.objects.create(
            user=cls.worker, employee_id="E-1", supervisor=cls.manager,
        )

    def submit(self):
        self.client.force_authenticate(self.worker)
        start = timezone.localdate() + timedelta(days=3)
        response = self.client.post(reverse("time-off-mine"), {
            "start_date": start, "end_date": start, "leave_type": "annual", "reason": "Private explanation",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["id"]

    def count(self):
        return self.client.get(reverse("leave-notifications-count")).data["count"]

    def test_manager_is_notified_and_decision_notifies_the_employee(self):
        pk = self.submit()
        self.assertEqual(self.count(), 0)
        self.client.force_authenticate(self.manager)
        self.assertEqual(self.count(), 1)
        item, = self.client.get(reverse("leave-notifications")).data
        self.assertEqual(item["href"], "/dashboard/my-team/time-off")
        self.assertNotIn("Private explanation", str(item))
        decision = reverse("time-off-decision", args=["team", pk])
        self.assertEqual(self.client.post(decision, {"status": "approved"}).status_code, 200)
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.client.post(decision, {"status": "approved"}).status_code, 400)

        self.client.force_authenticate(self.worker)
        self.assertEqual(self.count(), 1)
        notification, = self.client.get(reverse("leave-notifications")).data
        self.assertEqual(notification["message"], "Your leave request was approved.")
        self.assertEqual(notification["href"], "/dashboard/my-space/time-off")
        self.assertEqual(self.client.post(reverse("leave-notifications-read", args=[item["id"]])).status_code, 404)
        self.assertEqual(self.client.post(reverse("leave-notifications-read", args=[notification["id"]])).status_code, 204)
        self.assertEqual(self.count(), 0)

    def test_inactive_manager_routes_to_explicit_hr_reviewers_and_close_clears_unread(self):
        self.manager.is_active = False
        self.manager.save(update_fields=["is_active"])
        self.worker.roles.add(Role.objects.get(slug="hr"))
        pk = self.submit()
        self.assertEqual(self.count(), 0)
        self.assertCountEqual(
            LeaveNotification.objects.values_list("recipient_id", flat=True), [self.hr.pk, self.other_hr.pk]
        )
        self.client.force_authenticate(self.hr)
        item, = self.client.get(reverse("leave-notifications")).data
        self.assertEqual(item["href"], "/dashboard/hr/time-off")
        self.assertEqual(self.client.post(reverse("leave-notifications-read-all")).status_code, 204)
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.client.post(
            reverse("time-off-decision", args=["hr", pk]), {"status": "rejected"}
        ).status_code, 200)

        self.client.force_authenticate(self.other_hr)
        self.assertEqual(self.count(), 0)
        item, = self.client.get(reverse("leave-notifications")).data
        self.assertNotIn("waiting", item["message"])
        self.assertEqual(item["href"], "/dashboard/hr/time-off?view=reviewed")
        self.client.force_authenticate(self.worker)
        self.assertEqual(self.count(), 1)
        self.assertEqual(LeaveNotification.objects.get(recipient=self.worker).kind, LeaveNotification.Kind.DECLINED)
        self.assertEqual(TimeOffRequest.objects.get(pk=pk).status, TimeOffRequest.Status.REJECTED)

    def test_guests_cannot_read_notifications(self):
        self.assertEqual(self.client.get(reverse("leave-notifications")).status_code, 401)
        self.assertEqual(self.client.post(reverse("leave-notifications-read-all")).status_code, 401)
