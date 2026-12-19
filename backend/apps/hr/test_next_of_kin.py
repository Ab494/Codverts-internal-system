from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Role, RolePermission, User
from apps.audit.models import AuditLog
from apps.organization.models import EmployeeProfile

from .models import NextOfKin, SensitiveAccessLog


class KinTests(APITestCase):
    payload = {
        "full_name": "Sample Relative", "relationship": "Sibling", "phone": "0700000000",
        "alternative_phone": "+254 700 000 001", "email": "kin@example.test", "address": "Sample road",
    }

    @staticmethod
    def operator(name, *codes):
        user = User.objects.create(email=f"{name}@example.test")
        role = Role.objects.create(name=f"Kin {name}")
        for code in codes:
            RolePermission.objects.create(role=role, code=f"people.{code}")
        user.roles.add(role)
        return user

    @classmethod
    def setUpTestData(cls):
        cls.reader = cls.operator("reader", "view_records", "view_next_of_kin")
        cls.editor = cls.operator("editor", "view_records", "view_next_of_kin", "manage_next_of_kin")
        cls.basic = cls.operator("basic", "view_records", "view_personal_details", "manage_personal_details")
        cls.blind = cls.operator("blind", "view_records", "manage_next_of_kin")
        cls.limited = cls.operator("limited", "view_next_of_kin", "manage_next_of_kin")
        cls.person = EmployeeProfile.objects.create(user=cls.basic, employee_id="KIN-01")
        cls.other = EmployeeProfile.objects.create(user=cls.blind, employee_id="KIN-02")
        cls.url = reverse("people-kin-list", args=[cls.person.pk])
        cls.first = NextOfKin.objects.create(employee=cls.person, is_primary=True, **cls.payload)

    def setUp(self):
        self.client.force_authenticate(self.editor)

    def detail(self, contact):
        return reverse("people-kin-detail", args=[self.person.pk, contact.pk])

    def test_permissions(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.editor.is_active = False
        for user in (self.basic, self.blind, self.limited, self.editor, self.reader):
            self.client.force_authenticate(user)
            if user != self.reader:
                self.assertEqual(self.client.get(self.url).status_code, 403)
            self.assertEqual(self.client.post(self.url, self.payload, format="json").status_code, 403)
            self.assertEqual(self.client.patch(self.detail(self.first), {}, format="json").status_code, 403)
            self.assertEqual(self.client.delete(self.detail(self.first)).status_code, 403)
        self.assertFalse(SensitiveAccessLog.objects.exists())

    def test_no_implicit_privileged_role_access(self):
        for slug in ("administrator", "super-admin"):
            role, _ = Role.objects.get_or_create(slug=slug, defaults={"name": slug})
            user = User.objects.create(email=f"{slug}@example.test")
            user.roles.add(role)
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(self.url).status_code, 403)
            self.assertEqual(self.client.post(self.url, self.payload, format="json").status_code, 403)

    def test_scope_cache_and_audit(self):
        other = NextOfKin.objects.create(employee=self.other, is_primary=True, **self.payload)
        self.assertEqual(self.client.patch(self.detail(other), self.payload, format="json").status_code, 404)
        self.assertEqual(self.client.delete(self.detail(other)).status_code, 404)
        self.client.force_authenticate(self.reader)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response.data, [{**self.payload, "id": self.first.pk, "is_primary": True}])
        log = SensitiveAccessLog.objects.get()
        self.assertEqual((log.employee, log.user, log.kind), (self.person, self.reader, "next_of_kin"))
        for route in ("people-employee-list", "people-employee-detail"):
            url = reverse(route, args=[] if route.endswith("list") else [self.person.pk])
            result = self.client.get(url)
            self.assertEqual(result.status_code, 200)
            self.assertNotIn(self.payload["full_name"], result.content.decode())

    def test_invalid_fields(self):
        for field, value in (
            ("employee", self.other.pk), ("id", 1), ("phone", " --- "), ("phone", 123),
            ("alternative_phone", "abc"), ("is_primary", "false"), ("email", "invalid"),
            ("relationship", ""), ("full_name", " "), ("address", "x" * 301),
        ):
            with self.subTest(field=field):
                result = self.client.post(self.url, {**self.payload, field: value}, format="json")
                self.assertEqual(result.status_code, 400)
        self.assertEqual(self.client.patch(self.detail(self.first), {}, format="json").status_code, 400)
        self.assertEqual(NextOfKin.objects.count(), 1)

    def test_primary_lifecycle_and_metadata_only_audit(self):
        url = self.detail(self.first)
        self.assertEqual(self.client.post(self.url, {**self.payload, "full_name": "Second"}, format="json").status_code, 201)
        second = NextOfKin.objects.get(is_primary=False)
        self.assertEqual(self.client.delete(url).status_code, 400)
        self.assertEqual(self.client.patch(url, {"is_primary": False}, format="json").status_code, 400)
        result = self.client.patch(self.detail(second), {"is_primary": True, "email": ""}, format="json")
        self.assertEqual(result.status_code, 204)
        self.assertEqual(NextOfKin.objects.get(is_primary=True), second)
        second.refresh_from_db()
        self.assertEqual(second.email, "")
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.delete(self.detail(second)).status_code, 204)
        self.assertEqual(self.client.post(self.url, self.payload, format="json").status_code, 201)
        self.assertTrue(NextOfKin.objects.get().is_primary)
        logs = AuditLog.objects.filter(model_label="hr.NextOfKin")
        self.assertEqual(logs.count(), 6)
        for log in logs:
            self.assertEqual(log.actor, self.editor)
            self.assertFalse(log.changes)
            self.assertFalse(log.object_repr)

    def test_database_prevents_two_primaries(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            NextOfKin.objects.create(employee=self.person, is_primary=True, **self.payload)

    def test_audit_failure_rolls_back_promotion(self):
        with patch("apps.hr.next_of_kin.audit", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.client.post(self.url, {**self.payload, "is_primary": True}, format="json")
        self.assertTrue(NextOfKin.objects.get().is_primary)
