import importlib

from django.apps import apps as django_apps
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.catalogue import FORWARD, all_codes
from apps.accounts.models import Role, RolePermission
from apps.clients.models import Client

from .test_invoice_lifecycle import PAYMENTS, URL, body, make_user, today


def api_for(user):
    api = APIClient()
    api.force_authenticate(user)
    return api


def ids(response):
    return {row["id"] for row in response.json()["results"]}


class Base(TestCase):
    def setUp(self):
        self.acme = Client.objects.create(name="Acme Ltd")
        self.admin = api_for(make_user("root@example.com"))
        self.creator = api_for(make_user("creator@example.com", ("finance.create_invoice",)))
        self.creator2 = api_for(make_user("creator2@example.com", ("finance.create_invoice",)))
        self.approver = api_for(make_user("approver@example.com", ("finance.approve_invoice",)))
        self.canceller = api_for(make_user("canceller@example.com", ("finance.cancel_invoice",)))
        self.both = api_for(make_user("both@example.com", ("finance.create_invoice", "finance.approve_invoice")))

    def draft(self, api=None):
        response = (api or self.creator).post(URL, body(self.acme), format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    def issued(self):
        response = self.admin.post(URL, body(self.acme, issue=True), format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]


class ApprovalWorkflowTests(Base):
    def test_a_creator_makes_a_draft_and_cannot_approve_it(self):
        inv_id = self.draft()
        self.assertEqual(self.creator.post(URL, body(self.acme, issue=True), format="json").status_code, 400)
        self.assertEqual(self.creator.post(f"{URL}{inv_id}/issue/").status_code, 403)

    def test_an_approver_approves_someone_elses_draft(self):
        inv_id = self.draft()
        response = self.approver.post(f"{URL}{inv_id}/issue/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "unpaid")

    def test_someone_with_both_rights_creates_and_approves_in_one_step(self):
        response = self.both.post(URL, body(self.acme, issue=True), format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["status"], "unpaid")

    def test_cancelling_is_a_separate_right(self):
        inv_id = self.draft()
        self.approver.post(f"{URL}{inv_id}/issue/")
        self.assertEqual(self.approver.post(f"{URL}{inv_id}/cancel/").status_code, 403)
        self.assertEqual(self.canceller.post(f"{URL}{inv_id}/cancel/").json()["status"], "cancelled")
        other_draft = self.draft()
        self.assertEqual(self.canceller.post(f"{URL}{other_draft}/issue/").status_code, 403)

    def test_a_cancelled_invoice_stays_readable_so_a_corrected_one_can_start_from_it(self):
        inv_id = self.draft()
        self.approver.post(f"{URL}{inv_id}/issue/")
        self.canceller.post(f"{URL}{inv_id}/cancel/")
        for api in (self.canceller, self.creator):
            detail = api.get(f"{URL}{inv_id}/")
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(detail.json()["status"], "cancelled")
            self.assertEqual(len(detail.json()["items"]), 1)


class DraftOwnershipTests(Base):
    def setUp(self):
        super().setUp()
        self.editor = api_for(make_user("editor@example.com", ("finance.edit_invoice",)))
        self.deleter = api_for(make_user("deleter@example.com", ("finance.delete_invoice",)))

    def test_a_creator_edits_adds_to_and_deletes_their_own_draft(self):
        inv_id = self.draft()
        self.assertEqual(self.creator.patch(f"{URL}{inv_id}/", {"notes": "x"}, format="json").status_code, 200)
        added = self.creator.post(
            f"{URL}{inv_id}/items/", {"description": "Extra", "quantity": "1", "unit_price": "10"}, format="json"
        )
        self.assertEqual(added.status_code, 201, added.content)
        self.assertEqual(self.creator.delete(f"{URL}{inv_id}/").status_code, 204)

    def test_another_creators_draft_is_invisible_and_untouchable(self):
        inv_id = self.draft()
        self.assertEqual(self.creator2.patch(f"{URL}{inv_id}/", {"notes": "x"}, format="json").status_code, 404)
        self.assertEqual(self.creator2.delete(f"{URL}{inv_id}/").status_code, 404)

    def test_the_wider_rights_change_anyones_draft(self):
        inv_id = self.draft()
        self.assertEqual(self.editor.patch(f"{URL}{inv_id}/", {"notes": "x"}, format="json").status_code, 200)
        self.assertEqual(self.deleter.delete(f"{URL}{inv_id}/").status_code, 204)

    def test_a_creator_cannot_change_their_invoice_once_it_is_approved(self):
        inv_id = self.draft()
        self.approver.post(f"{URL}{inv_id}/issue/")
        self.assertEqual(self.creator.get(f"{URL}{inv_id}/").status_code, 200)
        self.assertEqual(self.creator.patch(f"{URL}{inv_id}/", {"notes": "x"}, format="json").status_code, 403)
        added = self.creator.post(
            f"{URL}{inv_id}/items/", {"description": "Extra", "quantity": "1", "unit_price": "10"}, format="json"
        )
        self.assertEqual(added.status_code, 403)
        self.assertEqual(self.creator.delete(f"{URL}{inv_id}/").status_code, 403)

    def test_an_approved_invoice_cannot_be_deleted_even_with_the_delete_right(self):
        inv_id = self.issued()
        self.assertEqual(self.deleter.delete(f"{URL}{inv_id}/").status_code, 400)


class InvoiceVisibilityTests(Base):
    def test_a_creator_sees_only_their_own_invoices(self):
        mine, theirs = self.draft(self.creator), self.draft(self.creator2)
        self.assertEqual(ids(self.creator.get(URL)), {mine})
        self.assertEqual(self.creator.get(f"{URL}{theirs}/").status_code, 404)

    def test_the_universal_right_and_the_process_roles_see_everything(self):
        mine, theirs = self.draft(self.creator), self.draft(self.creator2)
        viewer = api_for(make_user("viewer@example.com", ("finance.access_invoices",)))
        for api in (viewer, self.approver, self.canceller, self.admin):
            self.assertEqual(ids(api.get(URL)), {mine, theirs})

    def test_payment_roles_see_issued_invoices_but_no_drafts(self):
        draft, issued = self.draft(), self.issued()
        cashier = api_for(make_user("cashier@example.com", ("finance.access_payments", "finance.record_payment")))
        self.assertEqual(ids(cashier.get(URL)), {issued})
        self.assertEqual(cashier.get(f"{URL}{draft}/").status_code, 404)
        paid = cashier.post(
            PAYMENTS,
            {"invoice": issued, "amount": "100.00", "method": "mpesa", "paid_on": str(today())},
            format="json",
        )
        self.assertEqual(paid.status_code, 201, paid.content)

    def test_a_role_with_no_finance_rights_gets_nothing(self):
        stranger = api_for(make_user("stranger@example.com", ("systems.access",)))
        self.assertEqual(stranger.get(URL).status_code, 403)

    def test_payment_edit_rights_alone_do_not_expose_other_invoices(self):
        inv_id = self.issued()
        payment = self.admin.post(
            PAYMENTS,
            {"invoice": inv_id, "amount": "100.00", "method": "mpesa", "paid_on": str(today())},
            format="json",
        ).json()["id"]
        editor = api_for(make_user("payedit@example.com", ("finance.edit_payment",)))
        self.assertEqual(editor.patch(f"{PAYMENTS}{payment}/", {"notes": "x"}, format="json").status_code, 404)


class CataloguePermissionTests(TestCase):
    def test_the_new_codes_exist_and_follow_the_old_edit_right(self):
        for code in ("finance.approve_invoice", "finance.cancel_invoice"):
            self.assertIn(code, all_codes())
            self.assertIn(code, FORWARD["finance.edit"])

    def test_the_data_migration_grants_them_to_roles_that_could_edit(self):
        mod = importlib.import_module("apps.finance.migrations.0004_grant_approve_and_cancel_codes")
        editor_role = Role.objects.create(name="Old editor")
        reader_role = Role.objects.create(name="Old reader")
        RolePermission.objects.create(role=editor_role, code="finance.edit_invoice")
        RolePermission.objects.create(role=reader_role, code="finance.access_invoices")
        for _ in range(2):  # running it twice must not duplicate anything
            mod.forward(django_apps, None)
        granted = set(editor_role.grants.values_list("code", flat=True))
        self.assertEqual(granted, {"finance.edit_invoice", "finance.approve_invoice", "finance.cancel_invoice"})
        self.assertEqual(set(reader_role.grants.values_list("code", flat=True)), {"finance.access_invoices"})

    def test_the_seeded_finance_role_kept_its_abilities(self):
        codes = set(RolePermission.objects.filter(role__slug="finance").values_list("code", flat=True))
        self.assertTrue({"finance.approve_invoice", "finance.cancel_invoice"} <= codes)
