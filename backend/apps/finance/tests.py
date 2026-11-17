from datetime import date

from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.clients.models import Client
from apps.projects.models import Project

from .models import Invoice

URL = "/api/v1/invoices/"


def make_user(email, role=None, superuser=False):
    if superuser:
        return User.objects.create_superuser(email, "pw12345!", first_name="T", last_name="U")
    user = User.objects.create_user(email, "pw12345!", first_name="T", last_name="U")
    if role:
        user.roles.add(Role.objects.get_or_create(name=role)[0])
    return user


def make_invoice(client, project=None):
    return Invoice.objects.create(
        client=client,
        project=project,
        issue_date=date(2026, 11, 1),
        due_date=date(2026, 11, 30),
    )


def make_project(client):
    return Project.objects.create(name="Test system", client=client)


class InvoiceUnlinkedFilterTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(make_user("admin@example.com", superuser=True))
        self.client_obj = Client.objects.create(name="Acme Ltd")
        self.unlinked = make_invoice(self.client_obj)
        self.linked = make_invoice(self.client_obj, make_project(self.client_obj))

    def ids(self, query=""):
        response = self.api.get(URL + query)
        self.assertEqual(response.status_code, 200)
        return {row["id"] for row in response.json()["results"]}

    def test_unlinked_true_returns_only_invoices_without_a_project(self):
        self.assertEqual(self.ids("?unlinked=true"), {self.unlinked.id})

    def test_unlinked_false_returns_only_invoices_with_a_project(self):
        self.assertEqual(self.ids("?unlinked=false"), {self.linked.id})

    def test_no_param_returns_everything(self):
        self.assertEqual(self.ids(), {self.unlinked.id, self.linked.id})

    def test_existing_client_filter_still_works(self):
        other = Client.objects.create(name="Other Ltd")
        make_invoice(other)
        self.assertEqual(self.ids(f"?client={self.client_obj.id}"), {self.unlinked.id, self.linked.id})


class StandaloneInvoiceTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(make_user("admin@example.com", superuser=True))
        self.client_obj = Client.objects.create(name="Acme Ltd")

    def test_create_invoice_without_a_project(self):
        response = self.api.post(
            URL,
            {
                "client": self.client_obj.id,
                "issue_date": "2026-11-14",
                "due_date": "2026-11-28",
                "items": [
                    {"description": "Setup", "quantity": "2", "unit_price": "500.00", "sort_order": 0},
                    {"description": "Training", "quantity": "1", "unit_price": "250.00", "sort_order": 1},
                ],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertIsNone(body["project"])
        self.assertEqual(body["status"], "unpaid")
        self.assertEqual(body["total"], "1250.00")
        self.assertTrue(body["reference"].startswith("INV-"))


class InvoicePermissionTests(TestCase):
    def test_sales_role_cannot_read_or_create_invoices(self):
        api = APIClient()
        api.force_authenticate(make_user("sales@example.com", role="Sales"))
        self.assertEqual(api.get(URL).status_code, 403)
        self.assertEqual(api.post(URL, {}, format="json").status_code, 403)

    def test_finance_role_can_read_unlinked(self):
        api = APIClient()
        api.force_authenticate(make_user("fin@example.com", role="Finance"))
        self.assertEqual(api.get(URL + "?unlinked=true").status_code, 200)


class InvoiceTypeAndModuleTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(make_user("admin@example.com", superuser=True))
        self.client_obj = Client.objects.create(
            name="Acme Ltd", email="acme@example.com", phone="+254700000000", address="Nairobi"
        )

    def test_type_module_and_client_details_round_trip(self):
        response = self.api.post(
            URL,
            {
                "client": self.client_obj.id,
                "invoice_type": "new_system",
                "issue_date": "2026-11-14",
                "due_date": "2026-11-28",
                "items": [
                    {"description": "POS", "module": "POS", "quantity": "1", "unit_price": "1000", "sort_order": 0},
                ],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["invoice_type"], "new_system")
        self.assertEqual(body["items"][0]["module"], "POS")
        self.assertEqual(body["client_email"], "acme@example.com")
        self.assertEqual(body["client_phone"], "+254700000000")

    def test_type_defaults_to_other_and_can_be_filtered(self):
        make_invoice(self.client_obj)
        response = self.api.get(URL + "?invoice_type=other")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["results"]), 1)
        self.assertEqual(len(self.api.get(URL + "?invoice_type=upgrade").json()["results"]), 0)


class InvoicePaginationTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(make_user("pager@example.com", superuser=True))
        self.client_obj = Client.objects.create(name="Acme Ltd")

    def test_page_size_param_is_respected(self):
        for _ in range(3):
            make_invoice(self.client_obj)
        body = self.api.get(URL + "?page_size=2").json()
        self.assertEqual(body["count"], 3)
        self.assertEqual(len(body["results"]), 2)

    def test_page_size_is_capped(self):
        for _ in range(105):
            make_invoice(self.client_obj)
        body = self.api.get(URL + "?page_size=1000").json()
        self.assertEqual(body["count"], 105)
        self.assertEqual(len(body["results"]), 100)

    def test_list_can_be_sorted_by_the_register_columns(self):
        make_invoice(self.client_obj)
        for field in ("reference", "-reference", "client__name", "-client__name", "status", "-due_date"):
            self.assertEqual(self.api.get(URL + f"?ordering={field}").status_code, 200, field)
