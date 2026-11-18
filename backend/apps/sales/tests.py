from datetime import date

from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.clients.models import Client

from .models import Quotation, SalesOrder

URL = "/api/v1/sales-orders/"


def make_user(email, role=None):
    if role is None:
        return User.objects.create_superuser(email, "pw12345!", first_name="T", last_name="U")
    user = User.objects.create_user(email, "pw12345!", first_name="T", last_name="U")
    user.roles.add(Role.objects.get_or_create(name=role)[0])
    return user


def make_order(client):
    quotation = Quotation.objects.create(client=client, issue_date=date(2026, 11, 1))
    return SalesOrder.objects.create(quotation=quotation, client=client, order_date=date(2026, 11, 2))


class SalesOrderListTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(make_user("admin@example.com"))
        client = Client.objects.create(name="Acme Ltd")
        for _ in range(3):
            make_order(client)

    def test_page_size_param_is_respected(self):
        body = self.api.get(URL + "?page_size=2").json()
        self.assertEqual(body["count"], 3)
        self.assertEqual(len(body["results"]), 2)

    def test_list_can_be_sorted_by_the_register_columns(self):
        for field in ("reference", "-reference", "client__name", "status", "order_date", "-total_value"):
            self.assertEqual(self.api.get(URL + f"?ordering={field}").status_code, 200, field)

    def test_finance_can_read_but_not_create(self):
        finance = APIClient()
        finance.force_authenticate(make_user("fin@example.com", "Finance"))
        self.assertEqual(finance.get(URL).status_code, 200)
        self.assertEqual(finance.post(URL, {}, format="json").status_code, 403)


class QuotationApiTests(TestCase):
    URL = "/api/v1/quotations/"

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(make_user("quo@example.com"))
        self.acme = Client.objects.create(name="Acme Ltd")

    def post(self, **extra):
        payload = {
            "client": self.acme.id,
            "issue_date": "2026-11-18",
            "items": [{"description": "Setup", "quantity": "1", "unit_price": "1000", "sort_order": 0}],
            **extra,
        }
        return self.api.post(self.URL, payload, format="json")

    def test_quotation_is_created_for_a_client(self):
        response = self.post()
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertTrue(body["reference"].startswith("QUO-"))
        self.assertEqual(body["client_name"], "Acme Ltd")
        self.assertNotIn("opportunity", body)

    def test_quotation_without_a_client_is_rejected(self):
        response = self.api.post(
            self.URL, {"issue_date": "2026-11-18", "items": []}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_list_filters_by_client(self):
        other = Client.objects.create(name="Other Ltd")
        self.post()
        self.post(client=other.id)
        body = self.api.get(f"{self.URL}?client={self.acme.id}").json()
        self.assertEqual(body["count"], 1)
        self.assertEqual(body["results"][0]["client"], self.acme.id)

    def test_leads_and_opportunities_endpoints_are_gone(self):
        self.assertEqual(self.api.get("/api/v1/leads/").status_code, 404)
        self.assertEqual(self.api.get("/api/v1/opportunities/").status_code, 404)


import os
from unittest import mock

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class QuotationClientMigrationTests(TransactionTestCase):
    before = [("sales", "0003_alter_salesorder_quotation")]
    after = [("sales", "0005_remove_leads_opportunities")]

    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def tearDown(self):
        # Leave the test database fully migrated for whatever runs next.
        with mock.patch.dict(os.environ, {"ALLOW_DELETE_LEADS_OPPORTUNITIES": "1"}):
            self.migrate(self.after)

    def seed(self, apps):
        HistoricClient = apps.get_model("clients", "Client")
        Opportunity = apps.get_model("sales", "Opportunity")
        Quotation = apps.get_model("sales", "Quotation")
        client = HistoricClient.objects.create(name="Acme Ltd", slug="acme-ltd")
        opportunity = Opportunity.objects.create(client=client, name="Deal")
        Quotation.objects.create(opportunity=opportunity, reference="QUO-T-0001", issue_date=date(2026, 11, 1))
        return client

    def test_quotations_keep_their_client(self):
        apps = self.migrate(self.before)
        client = self.seed(apps)
        with mock.patch.dict(os.environ, {"ALLOW_DELETE_LEADS_OPPORTUNITIES": "1"}):
            apps = self.migrate(self.after)
        Quotation = apps.get_model("sales", "Quotation")
        self.assertEqual(Quotation.objects.get(reference="QUO-T-0001").client_id, client.id)

    def test_guard_refuses_while_opportunities_exist(self):
        apps = self.migrate(self.before)
        self.seed(apps)
        with mock.patch.dict(os.environ, {"ALLOW_DELETE_LEADS_OPPORTUNITIES": ""}):
            with self.assertRaises(RuntimeError):
                self.migrate(self.after)
