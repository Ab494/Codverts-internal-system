from datetime import date

from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.clients.models import Client
from apps.finance.models import Invoice, InvoiceItem

from .models import Project

URL = "/api/v1/projects/"


def make_invoice(client, **extra):
    invoice = Invoice.objects.create(
        client=client, issue_date=date(2026, 11, 1), due_date=date(2026, 11, 30), **extra
    )
    InvoiceItem.objects.create(invoice=invoice, description="Setup", quantity=1, unit_price="1000")
    return invoice


class SystemInvoiceLinkTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(
            User.objects.create_superuser("admin@example.com", "pw12345!", first_name="T", last_name="U")
        )
        self.acme = Client.objects.create(name="Acme Ltd")

    def create_system(self, **extra):
        payload = {"name": "POS", "kind": "custom", "client": self.acme.id, **extra}
        return self.api.post(URL, payload, format="json")

    def test_create_with_an_invoice_links_it(self):
        invoice = make_invoice(self.acme)
        response = self.create_system(invoice=invoice.id)
        self.assertEqual(response.status_code, 201, response.content)
        invoice.refresh_from_db()
        self.assertEqual(invoice.project_id, response.json()["id"])

    def test_create_without_or_with_null_invoice_still_works(self):
        self.assertEqual(self.create_system().status_code, 201)
        self.assertEqual(self.create_system(name="Second", invoice=None).status_code, 201)

    def test_cancelled_invoice_is_rejected_and_no_system_is_created(self):
        invoice = make_invoice(self.acme, status=Invoice.Status.CANCELLED)
        response = self.create_system(invoice=invoice.id)
        self.assertEqual(response.status_code, 400)
        self.assertIn("cancelled", str(response.json()["invoice"]))
        self.assertEqual(Project.objects.count(), 0)

    def test_an_invoice_cannot_be_claimed_by_two_systems(self):
        invoice = make_invoice(self.acme)
        self.assertEqual(self.create_system(invoice=invoice.id).status_code, 201)
        second = self.create_system(name="Second", invoice=invoice.id)
        self.assertEqual(second.status_code, 400)
        self.assertIn("already linked", str(second.json()["invoice"]))
        self.assertEqual(Project.objects.count(), 1)

    def test_another_clients_invoice_is_rejected_for_a_custom_system(self):
        other = Client.objects.create(name="Other Ltd")
        response = self.create_system(invoice=make_invoice(other).id)
        self.assertEqual(response.status_code, 400)
        self.assertIn("different client", str(response.json()["invoice"]))

    def test_saas_system_accepts_any_clients_invoice(self):
        invoice = make_invoice(self.acme)
        response = self.api.post(URL, {"name": "Platform", "kind": "saas", "invoice": invoice.id}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        invoice.refresh_from_db()
        self.assertEqual(invoice.project_id, response.json()["id"])

    def test_update_links_an_invoice_and_repeating_it_is_harmless(self):
        project_id = self.create_system().json()["id"]
        invoice = make_invoice(self.acme)
        for _ in range(2):
            response = self.api.patch(f"{URL}{project_id}/", {"invoice": invoice.id}, format="json")
            self.assertEqual(response.status_code, 200, response.content)
        invoice.refresh_from_db()
        self.assertEqual(invoice.project_id, project_id)

    def test_update_cannot_take_an_invoice_from_another_system(self):
        first = self.create_system().json()["id"]
        second = self.create_system(name="Second").json()["id"]
        invoice = make_invoice(self.acme)
        self.assertEqual(self.api.patch(f"{URL}{first}/", {"invoice": invoice.id}, format="json").status_code, 200)
        self.assertEqual(self.api.patch(f"{URL}{second}/", {"invoice": invoice.id}, format="json").status_code, 400)
        invoice.refresh_from_db()
        self.assertEqual(invoice.project_id, first)

    def test_unknown_invoice_id_is_rejected(self):
        self.assertEqual(self.create_system(invoice=999999).status_code, 400)
