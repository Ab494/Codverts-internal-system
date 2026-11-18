from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role, User

from .models import Client, ClientContact

URL = "/api/v1/clients/"


def make_user(email, role=None):
    if role is None:
        return User.objects.create_superuser(email, "pw12345!", first_name="T", last_name="U")
    user = User.objects.create_user(email, "pw12345!", first_name="T", last_name="U")
    user.roles.add(Role.objects.get_or_create(name=role)[0])
    return user


class ClientCompanyAndContactTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(make_user("admin@example.com"))

    def test_create_saves_company_and_primary_contact_together(self):
        response = self.api.post(
            URL,
            {
                "name": "Acme Ltd",
                "email": "info@acme.test",
                "address": "Nairobi",
                "primary_contact": {
                    "first_name": "Jane",
                    "last_name": "Doe",
                    "job_title": "Finance Manager",
                    "phone": "0700000000",
                },
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        client = Client.objects.get(name="Acme Ltd")
        contact = client.contacts.get()
        self.assertTrue(contact.is_primary)
        self.assertEqual((contact.first_name, contact.last_name, contact.job_title), ("Jane", "Doe", "Finance Manager"))
        self.assertEqual(len(response.json()["contacts"]), 1)

    def test_create_without_a_contact_still_works(self):
        response = self.api.post(URL, {"name": "Solo Ltd"}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(ClientContact.objects.count(), 0)

    def test_company_name_is_required(self):
        self.assertEqual(self.api.post(URL, {"name": ""}, format="json").status_code, 400)

    def test_contact_without_a_first_name_is_rejected_and_nothing_is_saved(self):
        response = self.api.post(
            URL, {"name": "Bad Ltd", "primary_contact": {"first_name": "", "last_name": "Doe"}}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Client.objects.count(), 0)

    def test_update_edits_the_existing_primary_contact(self):
        client = Client.objects.create(name="Old Name")
        ClientContact.objects.create(client=client, first_name="Old", last_name="Person", is_primary=True)
        response = self.api.patch(
            f"{URL}{client.id}/",
            {"name": "New Ltd", "primary_contact": {"first_name": "Jane", "last_name": "Doe"}},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        client.refresh_from_db()
        self.assertEqual(client.name, "New Ltd")
        self.assertEqual(client.contacts.count(), 1)
        self.assertEqual(client.contacts.get().first_name, "Jane")

    def test_update_adds_a_primary_contact_when_there_is_none(self):
        client = Client.objects.create(name="Acme Ltd")
        response = self.api.patch(
            f"{URL}{client.id}/", {"primary_contact": {"first_name": "Jane"}}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.content)
        contact = client.contacts.get()
        self.assertTrue(contact.is_primary)
        self.assertEqual(contact.first_name, "Jane")

    def test_update_without_a_contact_leaves_contacts_alone(self):
        client = Client.objects.create(name="Acme Ltd")
        ClientContact.objects.create(client=client, first_name="Jane", last_name="Doe", is_primary=True)
        self.assertEqual(self.api.patch(f"{URL}{client.id}/", {"industry": "Retail"}, format="json").status_code, 200)
        self.assertEqual(client.contacts.get().first_name, "Jane")


class ClientPermissionTests(TestCase):
    def test_sales_can_create_but_finance_cannot(self):
        sales = APIClient()
        sales.force_authenticate(make_user("sales@example.com", "Sales"))
        self.assertEqual(sales.post(URL, {"name": "A Ltd"}, format="json").status_code, 201)
        finance = APIClient()
        finance.force_authenticate(make_user("fin@example.com", "Finance"))
        self.assertEqual(finance.post(URL, {"name": "B Ltd"}, format="json").status_code, 403)
        self.assertEqual(finance.get(URL).status_code, 200)


class ClientPaginationTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(make_user("pager@example.com"))
        for name in ("Alpha Ltd", "Bravo Ltd", "Charlie Ltd"):
            Client.objects.create(name=name)

    def test_page_size_param_is_respected(self):
        body = self.api.get(URL + "?page_size=2").json()
        self.assertEqual(body["count"], 3)
        self.assertEqual(len(body["results"]), 2)

    def test_list_can_be_sorted_by_the_register_columns(self):
        for field in ("name", "-name", "status", "industry", "-updated_at"):
            self.assertEqual(self.api.get(URL + f"?ordering={field}").status_code, 200, field)
        names = [c["name"] for c in self.api.get(URL + "?ordering=-name").json()["results"]]
        self.assertEqual(names, ["Charlie Ltd", "Bravo Ltd", "Alpha Ltd"])
