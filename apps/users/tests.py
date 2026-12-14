from django.contrib.auth.models import Group
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APITestCase

from .models import CustomUser


class ArchivedAccountJWTTests(TestCase):
    def test_archive_blocks_existing_access_and_refresh_tokens(self):
        password = "Account-archive-test-45"
        user = CustomUser.objects.create_user("archived@example.test", password)
        credentials = {"email": user.email, "password": password}
        response = self.client.post(reverse("token_obtain_pair"), credentials)
        self.assertEqual(response.status_code, 200)
        tokens = response.json()
        headers = {"HTTP_AUTHORIZATION": f"JWT {tokens['access']}"}
        self.assertEqual(
            self.client.get(reverse("user-me"), **headers).status_code, 200
        )
        self.assertEqual(
            self.client.delete(
                reverse("user-detail", args=[user.pk]), **headers
            ).status_code,
            204,
        )

        self.assertEqual(
            self.client.get(reverse("user-me"), **headers).status_code, 401
        )
        self.assertEqual(
            self.client.post(
                reverse("token_refresh"), {"refresh": tokens["refresh"]}
            ).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(reverse("token_obtain_pair"), credentials).status_code, 401
        )


class UserReadAPITests(APITestCase):
    def test_admin_user_list_paginates_filters_and_prefetches_groups(self) -> None:
        admin = CustomUser.objects.create_superuser("admin@example.test")
        active = CustomUser.objects.create_user("active@example.test")
        inactive = CustomUser.objects.create_user(
            "inactive@example.test", is_active=False
        )
        group = Group.objects.create(name="Fleet managers")
        active.groups.add(group)
        inactive.groups.add(group)
        self.client.force_authenticate(admin)

        url = reverse("user-list")
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(url, {"page_size": 2})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 3)
        self.assertEqual(response.data["pages"], 2)
        group_queries = [query for query in queries if '"auth_group"' in query["sql"]]
        self.assertEqual(len(group_queries), 1)

        response = self.client.get(url, {"is_active": "false"})
        result = response.data["results"][0]
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(result["email"], inactive.email)
        self.assertEqual(result["groups"], [{"id": group.pk, "name": group.name}])

        self.client.force_authenticate(active)
        response = self.client.get(reverse("user-me"))
        self.assertNotIn("groups", response.data)
        self.assertEqual(self.client.get(url).status_code, 403)
