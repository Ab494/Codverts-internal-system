from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

User = get_user_model()


class UserPaginationTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            email="root@example.com", password="Passw0rd!x", first_name="Root", last_name="User"
        )
        for i in range(30):
            User.objects.create_user(
                email=f"u{i}@example.com", password="Passw0rd!x", first_name=f"User{i:02d}", last_name="Test"
            )
        self.client.force_authenticate(self.admin)

    def test_page_size_param_is_respected(self):
        res = self.client.get("/api/v1/users/?page_size=10")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data["results"]), 10)
        self.assertEqual(res.data["count"], 31)

    def test_page_size_is_capped(self):
        res = self.client.get("/api/v1/users/?page_size=1000")
        self.assertEqual(res.status_code, 200)
        self.assertLessEqual(len(res.data["results"]), 100)

    def test_can_sort_by_email_descending(self):
        res = self.client.get("/api/v1/users/?ordering=-email&page_size=5")
        emails = [u["email"] for u in res.data["results"]]
        self.assertEqual(emails, sorted(emails, reverse=True))
