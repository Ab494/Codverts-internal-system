from datetime import date

from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.clients.models import Client

from .models import Opportunity, Quotation, SalesOrder

URL = "/api/v1/sales-orders/"


def make_user(email, role=None):
    if role is None:
        return User.objects.create_superuser(email, "pw12345!", first_name="T", last_name="U")
    user = User.objects.create_user(email, "pw12345!", first_name="T", last_name="U")
    user.roles.add(Role.objects.get_or_create(name=role)[0])
    return user


def make_order(client):
    opportunity = Opportunity.objects.create(client=client, name="Deal")
    quotation = Quotation.objects.create(opportunity=opportunity, issue_date=date(2026, 11, 1))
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
