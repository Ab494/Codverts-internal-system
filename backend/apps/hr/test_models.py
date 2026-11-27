import datetime
import os
from unittest import mock

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings

from apps.organization.models import Department, EmployeeProfile
from apps.projects.vault import SecretsUnavailable

from .models import EmployeePrivate, EmploymentRecord, Position, blind_index

TEST_KEY = Fernet.generate_key().decode()
User = get_user_model()


def make_profile(n, **extra):
    user = User.objects.create_user(
        email=f"person{n}@x.test", password="x", first_name=f"Person{n}", last_name="Test"
    )
    return EmployeeProfile.objects.create(user=user, employee_id=f"E-{n}", **extra)


class PositionTests(TestCase):
    def test_title_is_unique_within_a_department(self):
        dept = Department.objects.create(name="Engineering")
        Position.objects.create(title="Developer", department=dept)
        with transaction.atomic(), self.assertRaises(IntegrityError):
            Position.objects.create(title="Developer", department=dept)

    def test_same_title_is_allowed_in_another_department(self):
        Position.objects.create(title="Manager", department=Department.objects.create(name="A"))
        Position.objects.create(title="Manager", department=Department.objects.create(name="B"))
        self.assertEqual(Position.objects.count(), 2)

    def test_title_is_unique_without_a_department(self):
        Position.objects.create(title="Driver")
        with transaction.atomic(), self.assertRaises(IntegrityError):
            Position.objects.create(title="Driver")


class EmploymentRecordTests(TestCase):
    def test_newest_effective_date_comes_first(self):
        profile = make_profile(1)
        old = EmploymentRecord.objects.create(
            employee=profile, effective_from=datetime.date(2026, 1, 1), reason="hired"
        )
        new = EmploymentRecord.objects.create(
            employee=profile, effective_from=datetime.date(2026, 6, 1), reason="promotion"
        )
        self.assertEqual(list(profile.employment_records.all()), [new, old])

    def test_a_person_cannot_supervise_themselves(self):
        profile = make_profile(2)
        record = EmploymentRecord(
            employee=profile,
            effective_from=datetime.date(2026, 1, 1),
            reason="hired",
            supervisor=profile.user,
        )
        with self.assertRaises(ValidationError):
            record.clean()

    def test_deleting_a_position_keeps_the_history(self):
        profile = make_profile(3)
        position = Position.objects.create(title="Analyst")
        record = EmploymentRecord.objects.create(
            employee=profile, effective_from=datetime.date(2026, 1, 1), reason="hired", position=position
        )
        position.delete()
        record.refresh_from_db()
        self.assertIsNone(record.position)


@override_settings(SECRETS_ENCRYPTION_KEY=TEST_KEY)
class EmployeePrivateTests(TestCase):
    def setUp(self):
        self.private = EmployeePrivate.objects.create(employee=make_profile(10))

    def test_secret_round_trips(self):
        self.private.set_secret("national_id", "12345678")
        self.private.save()
        fresh = EmployeePrivate.objects.get(pk=self.private.pk)
        self.assertEqual(fresh.get_secret("national_id"), "12345678")

    def test_database_holds_only_ciphertext(self):
        for name, value in (
            ("national_id", "12345678"),
            ("kra_pin", "A001234567B"),
            ("nssf_number", "NSSF998877"),
            ("sha_number", "SHA55443322"),
            ("bank_account_number", "0112233445566"),
        ):
            self.private.set_secret(name, value)
        self.private.save()
        row = EmployeePrivate.objects.filter(pk=self.private.pk).values().get()
        for value in ("12345678", "A001234567B", "NSSF998877", "SHA55443322", "0112233445566"):
            for column, stored in row.items():
                self.assertNotIn(value, str(stored), f"{value} leaked into {column}")

    def test_masked_shows_only_the_last_four(self):
        self.private.set_secret("bank_account_number", "0112 2334 4556 6")
        self.assertTrue(self.private.masked("bank_account_number").endswith("5566"))
        self.assertNotIn("0112", self.private.masked("bank_account_number"))

    def test_empty_value_clears_everything(self):
        self.private.set_secret("national_id", "12345678")
        self.private.set_secret("national_id", "")
        self.assertEqual(self.private.national_id_enc, "")
        self.assertEqual(self.private.national_id_last4, "")
        self.assertEqual(self.private.national_id_hash, "")
        self.assertEqual(self.private.masked("national_id"), "")
        self.assertEqual(self.private.get_secret("national_id"), "")

    def test_unknown_field_is_refused(self):
        with self.assertRaises(ValueError):
            self.private.set_secret("salary", "100000")
        with self.assertRaises(ValueError):
            self.private.get_secret("bank_name")

    def test_blind_index_ignores_spaces_and_case(self):
        self.assertEqual(blind_index("a001 234 567 b"), blind_index("A001234567B"))
        self.assertNotEqual(blind_index("A001234567B"), blind_index("A001234567C"))
        self.assertEqual(blind_index("   "), "")

    def test_duplicate_national_id_is_found_and_blocked(self):
        self.private.set_secret("national_id", "12345678")
        self.private.save()
        self.assertEqual(list(EmployeePrivate.with_identifier("national_id", "1234 5678")), [self.private])
        other = EmployeePrivate(employee=make_profile(11))
        other.set_secret("national_id", "12345678")
        with transaction.atomic(), self.assertRaises(IntegrityError):
            other.save()

    def test_blank_identifiers_do_not_clash(self):
        EmployeePrivate.objects.create(employee=make_profile(12))
        EmployeePrivate.objects.create(employee=make_profile(13))
        self.assertEqual(EmployeePrivate.objects.count(), 3)

    def test_only_national_id_and_kra_pin_are_searchable(self):
        with self.assertRaises(ValueError):
            EmployeePrivate.with_identifier("sha_number", "x")

    def test_text_form_does_not_show_numbers(self):
        self.private.set_secret("national_id", "12345678")
        self.assertNotIn("12345678", str(self.private))
        self.assertNotIn("12345678", repr(self.private))

    def test_missing_key_fails_loudly(self):
        with override_settings(SECRETS_ENCRYPTION_KEY=""), mock.patch.dict(
            os.environ, {"SECRETS_ENCRYPTION_KEY": ""}
        ):
            with self.assertRaises(SecretsUnavailable):
                self.private.set_secret("national_id", "12345678")