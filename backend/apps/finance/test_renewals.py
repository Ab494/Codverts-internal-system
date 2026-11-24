from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from apps.clients.models import Client
from apps.projects.models import Project

from .models import Invoice, RenewalPlan
from .services import add_year, generate_due, generate_renewal, period_end
from .test_invoice_lifecycle import URL, body, make_user, today

PLANS = "/api/v1/renewal-plans/"

MODULE_LINES = [
    {"description": "POS", "module": "POS", "quantity": "1", "unit_price": "5000", "sort_order": 0},
    {"description": "Reports", "module": "Reports", "quantity": "1", "unit_price": "3000", "sort_order": 1},
    {"description": "Setup", "module": "", "quantity": "1", "unit_price": "2000", "sort_order": 2},
]


def make_plan(client, days=20, **extra):
    data = {
        "client": client,
        "name": "School ERP annual renewal",
        "annual_amount": Decimal("12000.00"),
        "increase_percent": Decimal("10.00"),
        "tax_percent": Decimal("16.00"),
        "covered_modules": "POS, Reports",
        "next_renewal_date": today() + timedelta(days=days),
    }
    data.update(extra)
    return RenewalPlan.objects.create(**data)


class DateHelperTests(SimpleTestCase):
    def test_add_year_handles_leap_day(self):
        self.assertEqual(add_year(date(2028, 2, 29)), date(2029, 2, 28))
        self.assertEqual(add_year(date(2026, 3, 10)), date(2027, 3, 10))

    def test_period_end_is_the_day_before_the_next_anniversary(self):
        self.assertEqual(period_end(date(2026, 1, 1)), date(2026, 12, 31))
        self.assertEqual(period_end(date(2028, 2, 29)), date(2029, 2, 27))


class RenewalPlanApiTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(make_user("admin@example.com"))
        self.acme = Client.objects.create(name="Acme Ltd")

    def invoice(self, issue=True, items=None, **extra):
        payload = body(self.acme, issue=issue, **extra)
        if items is not None:
            payload["items"] = items
        response = self.api.post(URL, payload, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    def test_plan_is_set_up_from_an_issued_invoice_with_sensible_defaults(self):
        inv_id = self.invoice(items=MODULE_LINES, tax_percent="16")
        response = self.api.post(PLANS, {"source_invoice": inv_id, "annual_amount": "12000"}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        plan = response.json()
        self.assertEqual(plan["client"], self.acme.id)
        self.assertEqual(plan["covered_modules"], "POS, Reports")
        self.assertEqual(plan["next_renewal_date"], str(add_year(today())))
        self.assertEqual(Decimal(plan["tax_percent"]), Decimal("16"))
        self.assertIn("Acme Ltd", plan["name"])
        self.assertEqual(plan["status"], "active")

    def test_plan_takes_the_invoices_system(self):
        project = Project.objects.create(name="School ERP", client=self.acme)
        inv_id = self.invoice(project=project.id)
        plan = self.api.post(PLANS, {"source_invoice": inv_id, "annual_amount": "9000"}, format="json").json()
        self.assertEqual(plan["project"], project.id)
        self.assertIn("School ERP", plan["name"])

    def test_a_draft_or_cancelled_invoice_cannot_start_a_plan(self):
        draft = self.invoice(issue=False)
        self.assertEqual(
            self.api.post(PLANS, {"source_invoice": draft, "annual_amount": "100"}, format="json").status_code, 400
        )
        cancelled = self.invoice()
        self.api.post(f"{URL}{cancelled}/cancel/")
        self.assertEqual(
            self.api.post(PLANS, {"source_invoice": cancelled, "annual_amount": "100"}, format="json").status_code, 400
        )

    def test_an_invoice_can_only_start_one_plan(self):
        inv_id = self.invoice()
        first = self.api.post(PLANS, {"source_invoice": inv_id, "annual_amount": "100"}, format="json")
        self.assertEqual(first.status_code, 201, first.content)
        second = self.api.post(PLANS, {"source_invoice": inv_id, "annual_amount": "100"}, format="json")
        self.assertEqual(second.status_code, 400)

    def test_validation(self):
        inv_id = self.invoice()
        self.assertEqual(
            self.api.post(PLANS, {"source_invoice": inv_id, "annual_amount": "0"}, format="json").status_code, 400
        )
        self.assertEqual(
            self.api.post(
                PLANS, {"source_invoice": inv_id, "annual_amount": "100", "increase_percent": "150"}, format="json"
            ).status_code,
            400,
        )
        self.assertEqual(self.api.post(PLANS, {"annual_amount": "100"}, format="json").status_code, 400)
        other_project = Project.objects.create(name="Other", client=Client.objects.create(name="Other Ltd"))
        self.assertEqual(
            self.api.post(
                PLANS,
                {
                    "client": self.acme.id,
                    "project": other_project.id,
                    "annual_amount": "100",
                    "next_renewal_date": str(today()),
                },
                format="json",
            ).status_code,
            400,
        )

    def test_source_and_renewal_invoices_point_at_the_plan(self):
        inv_id = self.invoice()
        plan_id = self.api.post(PLANS, {"source_invoice": inv_id, "annual_amount": "100"}, format="json").json()["id"]
        self.assertEqual(self.api.get(f"{URL}{inv_id}/").json()["renewal_plan"], plan_id)
        plan = RenewalPlan.objects.get(pk=plan_id)
        plan.next_renewal_date = today() + timedelta(days=5)
        plan.save()
        renewal = generate_renewal(plan_id)
        detail = self.api.get(f"{URL}{renewal.id}/").json()
        self.assertEqual(detail["plan"], plan_id)
        self.assertEqual(detail["period_start"], str(plan.next_renewal_date))
        self.assertEqual(detail["invoice_type"], "annual_renewal")
        self.assertEqual(len(self.api.get(f"{URL}?invoice_type=annual_renewal").json()["results"]), 1)
        self.assertEqual(len(self.api.get(f"{URL}?plan={plan_id}").json()["results"]), 1)
        shown = self.api.get(f"{PLANS}{plan_id}/").json()["renewal_invoices"]
        self.assertEqual([r["id"] for r in shown], [renewal.id])

    def test_a_plan_with_invoices_cannot_be_deleted_but_an_empty_one_can(self):
        busy = make_plan(self.acme, days=5)
        generate_renewal(busy.pk)
        self.assertEqual(self.api.delete(f"{PLANS}{busy.id}/").status_code, 400)
        empty = make_plan(self.acme, days=300)
        self.assertEqual(self.api.delete(f"{PLANS}{empty.id}/").status_code, 204)

    def test_a_plan_can_be_paused_and_edited(self):
        plan = make_plan(self.acme)
        response = self.api.patch(
            f"{PLANS}{plan.id}/", {"status": "paused", "annual_amount": "15000", "covered_modules": "POS"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.content)
        plan.refresh_from_db()
        self.assertEqual((plan.status, plan.annual_amount, plan.covered_modules), ("paused", Decimal("15000.00"), "POS"))

    def test_the_client_of_a_plan_cannot_be_changed(self):
        plan = make_plan(self.acme)
        other = Client.objects.create(name="Other Ltd")
        self.assertEqual(self.api.patch(f"{PLANS}{plan.id}/", {"client": other.id}, format="json").status_code, 400)

    def test_permissions(self):
        inv_id = self.invoice()
        reader = APIClient()
        reader.force_authenticate(make_user("reader@example.com", ("finance.access_invoices",)))
        self.assertEqual(reader.get(PLANS).status_code, 200)
        self.assertEqual(
            reader.post(PLANS, {"source_invoice": inv_id, "annual_amount": "100"}, format="json").status_code, 403
        )
        editor = APIClient()
        editor.force_authenticate(make_user("editor@example.com", ("finance.access_invoices", "finance.edit_invoice")))
        self.assertEqual(
            editor.post(PLANS, {"source_invoice": inv_id, "annual_amount": "100"}, format="json").status_code, 201
        )


class RenewalGenerationTests(TestCase):
    def setUp(self):
        self.acme = Client.objects.create(name="Acme Ltd")

    def test_generates_a_draft_renewal_and_moves_the_plan_on(self):
        plan = make_plan(self.acme, days=20)
        start = plan.next_renewal_date
        invoice = generate_renewal(plan.pk)
        self.assertEqual(invoice.status, "draft")
        self.assertEqual(invoice.invoice_type, "annual_renewal")
        self.assertEqual(invoice.plan_id, plan.pk)
        self.assertEqual((invoice.period_start, invoice.period_end), (start, period_end(start)))
        self.assertEqual((invoice.issue_date, invoice.due_date), (today(), start))
        self.assertEqual(invoice.tax_percent, Decimal("16.00"))
        self.assertEqual(invoice.notes, "Covers: POS, Reports")
        line = invoice.items.get()
        self.assertEqual(line.unit_price, Decimal("12000.00"))
        self.assertIn("School ERP annual renewal", line.description)
        plan.refresh_from_db()
        self.assertEqual(plan.next_renewal_date, add_year(start))
        self.assertEqual(plan.annual_amount, Decimal("13200.00"))

    def test_nothing_is_generated_before_the_notice_window(self):
        plan = make_plan(self.acme, days=60)
        self.assertIsNone(generate_renewal(plan.pk))
        self.assertEqual(Invoice.objects.count(), 0)

    def test_paused_and_ended_plans_are_skipped(self):
        for status in ("paused", "ended"):
            plan = make_plan(self.acme, days=5, status=status)
            self.assertIsNone(generate_renewal(plan.pk))
            self.assertIsNone(generate_renewal(plan.pk, force=True))
        self.assertEqual(Invoice.objects.count(), 0)

    def test_an_overdue_renewal_is_due_today(self):
        plan = make_plan(self.acme, days=-5)
        invoice = generate_renewal(plan.pk)
        self.assertEqual(invoice.due_date, today())
        self.assertEqual(invoice.period_start, today() - timedelta(days=5))

    def test_generate_due_is_idempotent(self):
        make_plan(self.acme, days=10)
        make_plan(self.acme, days=200, name="Later plan")
        self.assertEqual(len(generate_due()), 1)
        self.assertEqual(len(generate_due()), 0)
        self.assertEqual(Invoice.objects.count(), 1)

    def test_the_command_reports_what_it_made(self):
        make_plan(self.acme, days=10)
        out = StringIO()
        call_command("generate_renewal_invoices", stdout=out)
        self.assertIn("1 renewal invoice(s) generated.", out.getvalue())
        again = StringIO()
        call_command("generate_renewal_invoices", stdout=again)
        self.assertIn("0 renewal invoice(s) generated.", again.getvalue())


class RenewalEndpointTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(make_user("admin@example.com"))
        self.acme = Client.objects.create(name="Acme Ltd")

    def test_generate_now_works_early_but_not_more_than_a_year_ahead(self):
        plan = make_plan(self.acme, days=100)
        first = self.api.post(f"{PLANS}{plan.id}/generate/")
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(first.json()["status"], "draft")
        self.assertEqual(first.json()["invoice_type"], "annual_renewal")
        self.assertEqual(self.api.post(f"{PLANS}{plan.id}/generate/").status_code, 400)

    def test_generate_now_refuses_an_inactive_plan(self):
        plan = make_plan(self.acme, days=5, status="paused")
        response = self.api.post(f"{PLANS}{plan.id}/generate/")
        self.assertEqual(response.status_code, 400)
        self.assertIn("active", str(response.json()))

    def test_generate_due_endpoint(self):
        make_plan(self.acme, days=10)
        make_plan(self.acme, days=300, name="Later")
        response = self.api.post(f"{PLANS}generate-due/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(response.json()["generated"]), 1)

    def test_deleting_a_draft_renewal_reopens_its_year(self):
        plan = make_plan(self.acme, days=10)
        start, amount = plan.next_renewal_date, plan.annual_amount
        invoice = generate_renewal(plan.pk)
        self.assertEqual(self.api.delete(f"{URL}{invoice.id}/").status_code, 204)
        plan.refresh_from_db()
        self.assertEqual((plan.next_renewal_date, plan.annual_amount), (start, amount))
        self.assertIsNotNone(generate_renewal(plan.pk))
