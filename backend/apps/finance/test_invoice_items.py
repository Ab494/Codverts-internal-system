from django.test import TestCase
from rest_framework.test import APIClient

from apps.clients.models import Client

from .test_invoice_lifecycle import PAYMENTS, URL, body, make_user, today


class InvoiceAddItemTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(make_user("admin@example.com"))
        self.acme = Client.objects.create(name="Acme Ltd")

    def create(self, issue=False, **extra):
        response = self.api.post(URL, body(self.acme, issue=issue, **extra), format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    def add(self, inv_id, **extra):
        payload = {"description": "Hosting", "module": "", "quantity": "1", "unit_price": "500", **extra}
        return self.api.post(f"{URL}{inv_id}/items/", payload, format="json")

    def pay(self, inv_id, amount):
        response = self.api.post(
            PAYMENTS,
            {"invoice": inv_id, "amount": amount, "method": "mpesa", "paid_on": str(today())},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)

    def test_add_to_a_draft_raises_the_total(self):
        inv_id = self.create()
        response = self.add(inv_id)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["total"], "1500.00")
        self.assertEqual(len(response.json()["items"]), 2)

    def test_new_line_goes_to_the_end(self):
        inv_id = self.create()
        items = self.add(inv_id).json()["items"]
        self.assertEqual(items[-1]["description"], "Hosting")
        self.assertEqual(items[-1]["sort_order"], items[-2]["sort_order"] + 1)

    def test_add_to_an_issued_invoice_with_no_payments_is_allowed(self):
        inv_id = self.create(issue=True)
        response = self.add(inv_id)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["status"], "unpaid")
        self.assertEqual(response.json()["total"], "1500.00")

    def test_add_is_refused_once_a_payment_exists(self):
        inv_id = self.create(issue=True)
        self.pay(inv_id, "100.00")
        response = self.add(inv_id)
        self.assertEqual(response.status_code, 400)
        self.assertIn("payment", str(response.json()))

    def test_add_is_refused_on_paid_and_cancelled_invoices(self):
        paid = self.create(issue=True)
        self.pay(paid, "1000.00")
        self.assertEqual(self.add(paid).status_code, 400)
        cancelled = self.create(issue=True)
        self.api.post(f"{URL}{cancelled}/cancel/")
        self.assertEqual(self.add(cancelled).status_code, 400)

    def test_the_lock_on_editing_existing_lines_still_holds(self):
        inv_id = self.create(issue=True)
        lines = {"items": [{"description": "x", "quantity": "1", "unit_price": "1", "sort_order": 0}]}
        self.assertEqual(self.api.patch(f"{URL}{inv_id}/", lines, format="json").status_code, 400)

    def test_bad_lines_are_rejected(self):
        inv_id = self.create()
        self.assertEqual(self.add(inv_id, quantity="0").status_code, 400)
        self.assertEqual(self.add(inv_id, unit_price="-5").status_code, 400)
        self.assertEqual(self.add(inv_id, description="").status_code, 400)
        self.assertEqual(self.api.get(f"{URL}{inv_id}/").json()["total"], "1000.00")

    def test_a_role_without_edit_rights_cannot_add(self):
        inv_id = self.create()
        reader = APIClient()
        reader.force_authenticate(make_user("reader@example.com", ("finance.access_invoices",)))
        response = reader.post(
            f"{URL}{inv_id}/items/",
            {"description": "x", "quantity": "1", "unit_price": "1"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
