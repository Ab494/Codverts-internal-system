from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, RolePermission, User
from apps.clients.models import Client
from apps.projects.models import Project

from .models import Invoice

URL = "/api/v1/invoices/"
PAYMENTS = "/api/v1/payments/"


def today():
    return timezone.now().date()


def make_user(email, codes=()):
    if not codes:
        return User.objects.create_superuser(email, "pw12345!", first_name="T", last_name="U")
    user = User.objects.create_user(email, "pw12345!", first_name="T", last_name="U")
    role = Role.objects.create(name=f"Role for {email}")
    for code in codes:
        RolePermission.objects.create(role=role, code=code)
    user.roles.add(role)
    return user


def body(client, price="1000.00", **extra):
    data = {
        "client": client.id,
        "issue_date": str(today()),
        "due_date": str(today() + timedelta(days=14)),
        "items": [{"description": "Setup", "quantity": "1", "unit_price": price, "sort_order": 0}],
    }
    data.update(extra)
    return data


class InvoiceLifecycleTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(make_user("admin@example.com"))
        self.acme = Client.objects.create(name="Acme Ltd")

    def create(self, **extra):
        return self.api.post(URL, body(self.acme, **extra), format="json")

    def create_issued(self, **extra):
        response = self.create(issue=True, **extra)
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    # ---- draft and issue
    def test_new_invoice_is_a_draft(self):
        response = self.create()
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["status"], "draft")

    def test_create_with_issue_makes_it_unpaid(self):
        response = self.create(issue=True)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["status"], "unpaid")

    def test_create_and_issue_needs_an_amount(self):
        response = self.create(issue=True, price="0")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Invoice.objects.count(), 0)

    def test_an_invoice_needs_at_least_one_line(self):
        response = self.api.post(URL, body(self.acme, items=[]), format="json")
        self.assertEqual(response.status_code, 400)

    def test_status_cannot_be_set_through_the_api(self):
        self.assertEqual(self.create(status="paid").json()["status"], "draft")
        inv_id = self.create_issued()
        response = self.api.patch(f"{URL}{inv_id}/", {"status": "paid"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "unpaid")

    def test_issue_action_moves_a_draft_to_unpaid_once(self):
        inv_id = self.create().json()["id"]
        self.assertEqual(self.api.post(f"{URL}{inv_id}/issue/").json()["status"], "unpaid")
        self.assertEqual(self.api.post(f"{URL}{inv_id}/issue/").status_code, 400)

    def test_issuing_a_past_due_draft_gives_overdue(self):
        inv_id = self.create(due_date=str(today() - timedelta(days=3))).json()["id"]
        self.assertEqual(self.api.post(f"{URL}{inv_id}/issue/").json()["status"], "overdue")

    def test_payments_are_refused_on_a_draft(self):
        inv_id = self.create().json()["id"]
        response = self.api.post(
            PAYMENTS,
            {"invoice": inv_id, "amount": "100.00", "method": "mpesa", "paid_on": str(today())},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Issue this invoice", str(response.json()))

    # ---- editing
    def test_a_draft_can_be_edited_freely(self):
        inv_id = self.create().json()["id"]
        response = self.api.patch(
            f"{URL}{inv_id}/",
            {"items": [{"description": "Bigger", "quantity": "1", "unit_price": "2500", "sort_order": 0}]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["total"], "2500.00")

    def test_an_issued_invoice_locks_lines_and_money(self):
        url = f"{URL}{self.create_issued()}/"
        lines = {"items": [{"description": "x", "quantity": "1", "unit_price": "1", "sort_order": 0}]}
        self.assertEqual(self.api.patch(url, lines, format="json").status_code, 400)
        self.assertEqual(self.api.patch(url, {"tax_percent": "16"}, format="json").status_code, 400)
        self.assertEqual(
            self.api.patch(url, {"tax_percent": "0.00", "notes": "Thank you"}, format="json").status_code, 200
        )

    def test_moving_the_due_date_forward_clears_overdue(self):
        inv_id = self.create_issued(due_date=str(today() - timedelta(days=3)))
        url = f"{URL}{inv_id}/"
        self.assertEqual(self.api.get(url).json()["status"], "overdue")
        response = self.api.patch(url, {"due_date": str(today() + timedelta(days=10))}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "unpaid")

    # ---- cancel and delete
    def test_cancel_works_without_payments_and_locks_the_invoice(self):
        inv_id = self.create_issued()
        self.assertEqual(self.api.post(f"{URL}{inv_id}/cancel/").json()["status"], "cancelled")
        self.assertEqual(self.api.patch(f"{URL}{inv_id}/", {"notes": "x"}, format="json").status_code, 400)

    def test_cancel_is_refused_once_a_payment_exists(self):
        inv_id = self.create_issued()
        paid = self.api.post(
            PAYMENTS,
            {"invoice": inv_id, "amount": "100.00", "method": "mpesa", "paid_on": str(today())},
            format="json",
        )
        self.assertEqual(paid.status_code, 201, paid.content)
        self.assertEqual(self.api.post(f"{URL}{inv_id}/cancel/").status_code, 400)

    def test_only_drafts_can_be_deleted(self):
        draft = self.create().json()["id"]
        issued = self.create_issued()
        self.assertEqual(self.api.delete(f"{URL}{draft}/").status_code, 204)
        self.assertEqual(self.api.delete(f"{URL}{issued}/").status_code, 400)
        self.assertTrue(Invoice.objects.filter(pk=issued).exists())
        self.assertFalse(Invoice.objects.filter(pk=draft).exists())

    # ---- linking to a system from the invoice
    def test_link_and_unlink_a_system_from_the_invoice(self):
        project = Project.objects.create(name="POS", client=self.acme)
        url = f"{URL}{self.create_issued()}/"
        self.assertEqual(self.api.patch(url, {"project": project.id}, format="json").json()["project"], project.id)
        self.assertIsNone(self.api.patch(url, {"project": None}, format="json").json()["project"])

    def test_a_draft_can_be_created_already_linked(self):
        project = Project.objects.create(name="POS", client=self.acme)
        response = self.create(project=project.id)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["project"], project.id)

    def test_another_clients_system_is_refused(self):
        other_project = Project.objects.create(name="Other POS", client=Client.objects.create(name="Other Ltd"))
        url = f"{URL}{self.create_issued()}/"
        response = self.api.patch(url, {"project": other_project.id}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("different client", str(response.json()))


class InvoicePermissionTests(TestCase):
    def setUp(self):
        self.acme = Client.objects.create(name="Acme Ltd")

    def api_for(self, codes):
        api = APIClient()
        api.force_authenticate(make_user("user@example.com", codes))
        return api

    def test_a_creator_without_edit_rights_can_only_make_drafts(self):
        api = self.api_for(("finance.access_invoices", "finance.create_invoice"))
        draft = api.post(URL, body(self.acme), format="json")
        self.assertEqual(draft.status_code, 201, draft.content)
        self.assertEqual(draft.json()["status"], "draft")
        self.assertEqual(api.post(URL, body(self.acme, issue=True), format="json").status_code, 400)
        inv_id = draft.json()["id"]
        self.assertEqual(api.post(f"{URL}{inv_id}/issue/").status_code, 403)
        self.assertEqual(api.post(f"{URL}{inv_id}/cancel/").status_code, 403)

    def test_a_role_with_approve_and_cancel_rights_can_issue_and_cancel(self):
        api = self.api_for(
            ("finance.access_invoices", "finance.create_invoice", "finance.approve_invoice", "finance.cancel_invoice")
        )
        created = api.post(URL, body(self.acme, issue=True), format="json")
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual(created.json()["status"], "unpaid")
        self.assertEqual(api.post(f"{URL}{created.json()['id']}/cancel/").status_code, 200)
