from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from .models import Department, EmployeeProfile
from .serializers import TeamMemberDetailSerializer, TeamMemberSerializer

NEW_PERSONAL_FIELDS = {"date_of_birth", "probation_ends_on", "emergency_contact_name", "emergency_contact_phone"}


class DepartmentParentTests(TestCase):
    def test_a_department_can_sit_under_another(self):
        parent = Department.objects.create(name="Engineering")
        child = Department.objects.create(name="Backend", parent=parent)
        child.full_clean()
        self.assertEqual(list(parent.children.all()), [child])

    def test_top_level_department_has_no_parent(self):
        self.assertIsNone(Department.objects.create(name="Admin").parent)

    def test_department_cannot_sit_under_itself(self):
        dept = Department.objects.create(name="Ops")
        dept.parent = dept
        with self.assertRaises(ValidationError):
            dept.full_clean()

    def test_departments_cannot_form_a_loop(self):
        a = Department.objects.create(name="A")
        b = Department.objects.create(name="B", parent=a)
        a.parent = b
        with self.assertRaises(ValidationError):
            a.full_clean()


class ProfileFieldTests(TestCase):
    def test_new_fields_default_to_empty(self):
        user = get_user_model().objects.create_user(
            email="p@x.test", password="x", first_name="P", last_name="Q"
        )
        profile = EmployeeProfile.objects.create(user=user, employee_id="E-1")
        profile.refresh_from_db()
        self.assertIsNone(profile.date_of_birth)
        self.assertIsNone(profile.probation_ends_on)
        self.assertEqual(profile.emergency_contact_name, "")
        self.assertEqual(profile.emergency_contact_phone, "")

    def test_text_fields_have_a_database_default_for_older_code(self):
        for name in ("emergency_contact_name", "emergency_contact_phone"):
            self.assertEqual(EmployeeProfile._meta.get_field(name).db_default, "")

    def test_staff_directory_does_not_expose_the_new_fields(self):
        for serializer in (TeamMemberSerializer, TeamMemberDetailSerializer):
            self.assertFalse(NEW_PERSONAL_FIELDS & set(serializer.Meta.fields))
