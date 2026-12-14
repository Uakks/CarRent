from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework_simplejwt.tokens import RefreshToken

from apps.categories.models import Category
from apps.categories.tasks import refresh_all_category_statistics


User = get_user_model()


def jwt_headers(user) -> dict[str, str]:
    token = str(RefreshToken.for_user(user).access_token)
    return {"HTTP_AUTHORIZATION": f"JWT {token}"}


class CategoryAPITest(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="user@example.test", password="Password123!"
        )
        self.admin = User.objects.create_superuser(
            email="admin@example.test", password="Password123!"
        )
        self.category = Category.objects.create(
            slug="sedan",
            name_en="Sedan",
            name_ru="Седан",
            name_kk="Седан",
            description_en="Comfortable city car",
            description_ru="Комфортный городской автомобиль",
            description_kk="Қалалық көлік",
        )

    def test_list_is_public_and_defaults_to_english(self):
        response = self.client.get(reverse("category-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["name"], "Sedan")

    def test_list_respects_accept_language_ru(self):
        response = self.client.get(
            reverse("category-list"), HTTP_ACCEPT_LANGUAGE="ru"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["name"], "Седан")

    def test_slug_filter_and_annotation_use_a_separate_cache_entry(self) -> None:
        url = reverse("category-list")
        self.assertEqual(self.client.get(url).data["count"], 1)
        self.assertEqual(
            self.client.get(url, {"slug": "missing"}).data["count"], 0
        )
        response = self.client.get(url, {"slug": "sedan"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["cars_count"], 0)

    def test_jwt_requests_use_the_users_saved_language(self):
        self.user.preferred_language = "kk"
        self.user.save(update_fields=["preferred_language"])
        response = self.client.get(
            reverse("category-list"), HTTP_ACCEPT_LANGUAGE="ru", **jwt_headers(self.user)
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Language"], "kk")
        self.assertEqual(response.data["results"][0]["description"], "Қалалық көлік")

    def test_non_admin_cannot_create_category(self):
        response = self.client.post(
            reverse("category-list"),
            {
                "slug": "suv",
                "name_en": "SUV",
                "name_ru": "Внедорожник",
                "name_kk": "Жол талғамайтын",
            },
            content_type="application/json",
            **jwt_headers(self.user),
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_can_create_update_and_soft_delete_category(self):
        headers = jwt_headers(self.admin)
        create_resp = self.client.post(
            reverse("category-list"),
            {
                "slug": "suv",
                "name_en": "SUV",
                "name_ru": "Внедорожник",
                "name_kk": "Жол талғамайтын",
            },
            content_type="application/json",
            **headers,
        )
        self.assertEqual(create_resp.status_code, 201)
        cat_id = create_resp.data["id"]

        patch_resp = self.client.patch(
            reverse("category-detail", args=[cat_id]),
            {"name_en": "Crossover SUV"},
            content_type="application/json",
            **headers,
        )
        self.assertEqual(patch_resp.status_code, 200)
        self.assertEqual(patch_resp.data["name_en"], "Crossover SUV")

        stats_resp = self.client.get(reverse("category-stats", args=[cat_id]))
        self.assertEqual(stats_resp.status_code, 200)
        self.assertEqual(stats_resp.data["cars_count"], 0)

        delete_resp = self.client.delete(
            reverse("category-detail", args=[cat_id]), **headers
        )
        self.assertEqual(delete_resp.status_code, 204)
        self.assertIsNotNone(Category.objects.get(pk=cat_id).deleted_at)

    def test_refresh_all_category_statistics_task(self):
        updated = refresh_all_category_statistics()
        self.assertEqual(updated, 1)
        stats = cache.get(f"categories:stats:{self.category.pk}")
        self.assertEqual(stats["cars_count"], 0)
