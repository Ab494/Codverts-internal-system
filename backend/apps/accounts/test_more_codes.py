from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Role, RolePermission

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
MISSING = 999999
URL = {'ClientViewSet': '/api/v1/clients/', 'ClientContactViewSet': '/api/v1/client-contacts/', 'ClientActivityViewSet': '/api/v1/client-activities/', 'InvoiceViewSet': '/api/v1/invoices/', 'PaymentViewSet': '/api/v1/payments/', 'DepartmentViewSet': '/api/v1/departments/', 'SkillViewSet': '/api/v1/skills/', 'EmployeeProfileViewSet': '/api/v1/employee-profiles/', 'TeamViewSet': '/api/v1/team/'}


def user_with(codes, email):
    role = Role.objects.create(name=f"Role {email}")
    for code in codes:
        RolePermission.objects.create(role=role, code=code)
    user = User.objects.create_user(email=email, password="x")
    user.roles.add(role)
    return user


class MoreCodeTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.n = 0

    def status(self, codes, method, url, data=None):
        self.n += 1
        self.api.force_authenticate(user=user_with(codes, f"u{self.n}@test.local"))
        return getattr(self.api, method)(url, data or {}, format="json", **H).status_code

    def ok(self, codes, method, url, data=None):
        self.assertNotEqual(self.status(codes, method, url, data), 403, (codes, method, url))

    def no(self, codes, method, url, data=None):
        self.assertEqual(self.status(codes, method, url, data), 403, (codes, method, url))

    def item(self, key):
        return f"{URL[key]}{MISSING}/"

    def test_clients(self):
        c = URL["ClientViewSet"]
        self.ok(["clients.add_client"], "post", c)
        self.no(["clients.edit_client"], "post", c)
        self.ok(["clients.edit_client"], "patch", self.item("ClientViewSet"))
        self.no(["clients.add_client"], "patch", self.item("ClientViewSet"))
        self.ok(["clients.delete_client"], "delete", self.item("ClientViewSet"))
        self.no(["clients.edit_client"], "delete", self.item("ClientViewSet"))
        self.assertEqual(self.status(["clients.access"], "get", c), 200)

    def test_contacts_and_notes(self):
        k, a = URL["ClientContactViewSet"], URL["ClientActivityViewSet"]
        self.ok(["clients.add_contacts"], "post", k)
        self.no(["clients.edit_contacts"], "post", k)
        self.ok(["clients.edit_contacts"], "delete", self.item("ClientContactViewSet"))
        self.no(["clients.add_contacts"], "delete", self.item("ClientContactViewSet"))
        self.ok(["clients.add_notes"], "post", a)
        self.no(["clients.edit_client"], "post", a)

    def test_invoices_and_payments(self):
        i, p = URL["InvoiceViewSet"], URL["PaymentViewSet"]
        self.ok(["finance.create_invoice"], "post", i)
        self.no(["finance.edit_invoice"], "post", i)
        self.ok(["finance.edit_invoice"], "patch", self.item("InvoiceViewSet"))
        # A creator may change their own drafts, so the permission check passes and a missing id is a 404.
        self.assertEqual(self.status(["finance.create_invoice"], "patch", self.item("InvoiceViewSet")), 404)
        self.ok(["finance.delete_invoice"], "delete", self.item("InvoiceViewSet"))
        self.no(["finance.edit_invoice"], "delete", self.item("InvoiceViewSet"))
        self.assertEqual(self.status(["finance.access_invoices"], "get", i), 200)
        self.assertEqual(self.status(["finance.access_payments"], "get", i), 200)
        self.no(["finance.record_payment"], "get", i)
        self.ok(["finance.record_payment"], "post", p)
        self.no(["finance.edit_payment"], "post", p)
        self.ok(["finance.edit_payment"], "patch", self.item("PaymentViewSet"))
        self.ok(["finance.delete_payment"], "delete", self.item("PaymentViewSet"))
        self.no(["finance.record_payment"], "delete", self.item("PaymentViewSet"))
        self.assertEqual(self.status(["finance.access_payments"], "get", p), 200)

    def test_organization_and_team(self):
        d, s, pr, t = URL["DepartmentViewSet"], URL["SkillViewSet"], URL["EmployeeProfileViewSet"], URL["TeamViewSet"]
        self.assertEqual(self.status(["organization.access_departments"], "get", d), 200)
        self.ok(["organization.add_departments"], "post", d)
        self.no(["organization.edit_departments"], "post", d)
        self.ok(["organization.edit_departments"], "patch", self.item("DepartmentViewSet"))
        self.no(["organization.add_departments"], "patch", self.item("DepartmentViewSet"))
        self.ok(["organization.manage_skills"], "post", s)
        self.no(["organization.add_departments"], "post", s)
        self.ok(["team.edit_profiles"], "post", pr)
        self.no(["team.access"], "post", pr)
        self.assertEqual(self.status(["team.access"], "get", t), 200)
        self.no(["team.access"], "get", self.item("TeamViewSet"))
        self.ok(["team.view_profiles"], "get", self.item("TeamViewSet"))
