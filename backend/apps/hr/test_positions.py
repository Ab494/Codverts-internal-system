from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.organization.models import Department, EmployeeProfile

from .models import EmploymentRecord, Position
from .positions import PositionRow, register_rows


class PositionRegisterTests(APITestCase):
    @staticmethod
    def operator(name, *codes):
        user = User.objects.create(email=f"positions-{name}@example.test")
        role = Role.objects.create(name=f"Positions {name}")
        for code in codes:
            RolePermission.objects.create(role=role, code=f"people.{code}")
        user.roles.add(role)
        return user

    @classmethod
    def setUpTestData(cls):
        cls.today = timezone.localdate()
        cls.manager = cls.operator("manager", "manage_positions", "view_records")
        cls.reader = cls.operator("reader", "view_records")
        cls.writer = cls.operator("writer", "manage_positions")
        cls.team = Department.objects.create(name="Position Engineering")
        cls.local = Position.objects.create(title="Engineer", department=cls.team)
        cls.shared = Position.objects.create(title="Engineer")
        cls.retired = Position.objects.create(title="Former role", is_active=False)
        cls.url = reverse("people-position-list")
        cls.detail = reverse("people-position-detail", args=[cls.local.pk])

    def setUp(self):
        self.client.force_authenticate(self.manager)

    def person(self, number):
        user = User.objects.create(email=f"staff-{number}@example.test")
        return EmployeeProfile.objects.create(user=user, employee_id=f"STAFF-TEST-{number}", job_title="Engineer")

    def assign(self, person, position, days=0, status="active"):
        EmploymentRecord.objects.create(
            employee=person, position=position, status=status, reason="correction",
            department=position.department if position else None,
            effective_from=self.today + timedelta(days=days),
        )

    def rows(self, **params):
        result = self.client.get(self.url, params)
        self.assertEqual(result.status_code, 200)
        return {row["id"]: row["current_assignments"] for row in result.data["results"]}

    def test_both_grants_and_active_account_required(self):
        for url in (self.url, self.detail):
            self.client.force_authenticate(None)
            self.assertEqual(self.client.get(url).status_code, 401)
            self.manager.is_active = False
            for actor in (self.reader, self.writer, self.manager):
                self.client.force_authenticate(actor)
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_transfers_same_day_corrections_and_future_records(self):
        person = self.person(1)
        self.assign(person, self.local, -1)
        self.assign(person, self.shared)
        self.assign(person, self.retired)
        self.assign(person, self.local, 1)
        self.assertEqual(self.rows(assigned="yes"), {self.retired.pk: 1})
        self.assertEqual(self.rows(status="active", assigned="yes"), {})
        self.assertEqual(self.rows(status="inactive"), {self.retired.pk: 1})
        self.assertEqual(self.rows(assigned="no"), {self.local.pk: 0, self.shared.pk: 0})

    def test_exit_cleared_position_future_hire_and_legacy_title(self):
        for number in range(3):
            person = self.person(number)
            self.assign(person, self.local, -1)
            self.assign(person, (self.local, None, None)[number],
                        status="terminated" if number < 2 else "active")
        self.assign(self.person(3), self.local, 1)
        self.person(4)
        self.assertEqual(self.rows(assigned="yes"), {})

    def test_counts_multiple_staff_without_returning_their_details(self):
        for number, status in enumerate(("active", "suspended", "on_leave")):
            self.assign(self.person(number), self.local, status=status)
        result = self.client.get(self.detail)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["current_assignments"], 3)
        self.assertEqual(result.data["as_of"], self.today.isoformat())
        self.assertEqual(result.data["department_name"], self.team.name)
        self.assertIn("no-store", result["Cache-Control"])
        self.assertNotIn("example.test", result.content.decode())
        self.assertNotIn("STAFF-TEST-", result.content.decode())
        self.assertEqual(
            result.data["position_code"],
            f"POS-{self.local.pk:06d}",
        )
        self.assertSetEqual(
            set(result.data),
            {
                "id", "title", "description", "department",
                "department_name", "position_code", "capacity_version",
                "authorized_headcount", "vacant", "over_capacity",
                "projection", "is_active", "current_assignments",
                "as_of", "updated_at",
            },
        )
        self.assertNotIn("vacancies", result.data)

    def test_scoped_search_and_validation(self):
        self.assertEqual(self.rows(search="ENGINEER", scope="global"), {self.shared.pk: 0})
        self.assertEqual(self.rows(search="engineering", department=self.team.pk), {self.local.pk: 0})
        self.assertEqual(self.rows(scope="department"), {self.local.pk: 0})
        for params in ({"department": -1}, {"scope": "global", "department": self.team.pk},
                       {"status": "archived"}, {"assigned": "maybe"}):
            self.assertEqual(self.client.get(self.url, params).status_code, 400)

    def test_list_serialization_uses_one_query(self):
        with self.assertNumQueries(1):
            rows = PositionRow(register_rows(self.today), many=True).data
        self.assertEqual(len(rows), 3)

    def test_register_cannot_mutate_positions(self):
        self.assertEqual(self.client.post(self.url, {"title": "New"}).status_code, 405)
        self.assertEqual(self.client.patch(self.detail, {"title": "Rename"}).status_code, 405)
        self.assertEqual(self.client.delete(self.detail).status_code, 405)
        self.assertEqual(Position.objects.count(), 3)
