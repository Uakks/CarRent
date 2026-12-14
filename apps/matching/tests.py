from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.cars.models import AvailabilityBlock, Brand, Car, CarModel, City
from apps.categories.models import Category
from apps.matching.caches import preference_summary_key, safe_cache_get
from apps.matching.forms import MatchingPreferenceAdminForm
from apps.matching.models import MatchingPreference
from apps.matching.tasks import refresh_saved_matches
from apps.orders.models import RentalOrder

User = get_user_model()


class MatchingPreferenceAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="renter@example.com",
            password="StrongPassword123!",
            first_name="Meruert",
            preferred_language="en",
        )
        self.ru_user = User.objects.create_user(
            email="ru_renter@example.com",
            password="StrongPassword123!",
            first_name="Aisana",
            preferred_language="ru",
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="StrongPassword123!",
            first_name="Other",
        )
        self.car_owner = User.objects.create_user(
            email="owner@example.com",
            password="StrongPassword123!",
            first_name="Owner",
        )
        self.admin = User.objects.create_superuser(
            email="admin@example.com",
            password="StrongPassword123!",
        )

        self.almaty = City.objects.create(
            slug="almaty", name_en="Almaty", name_ru="Алматы", name_kk="Алматы"
        )
        self.astana = City.objects.create(
            slug="astana", name_en="Astana", name_ru="Астана", name_kk="Астана"
        )
        self.suv = Category.objects.create(
            slug="suv", name_en="SUV", name_ru="Внедорожник", name_kk="Жол талғамайтын"
        )
        self.sedan = Category.objects.create(
            slug="sedan", name_en="Sedan", name_ru="Седан", name_kk="Седан"
        )
        self.toyota = Brand.objects.create(name="Toyota")
        self.bmw = Brand.objects.create(name="BMW")
        self.camry_model = CarModel.objects.create(brand=self.toyota, name="Camry")
        self.rav4_model = CarModel.objects.create(brand=self.toyota, name="RAV4")
        self.x5_model = CarModel.objects.create(brand=self.bmw, name="X5")

        self.car_match = Car.objects.create(
            owner=self.car_owner,
            category=self.suv,
            model=self.rav4_model,
            city=self.almaty,
            year=2023,
            color="White",
            transmission="automatic",
            fuel_type="hybrid",
            seats=5,
            mileage_km=15000,
            price_per_day=Decimal("30000.00"),
            currency="KZT",
            pickup_address="Almaty, Abay 10",
            description_en="Clean hybrid SUV",
            description_ru="Чистый гибридный кроссовер",
            status="active",
        )
        self.car_expensive = Car.objects.create(
            owner=self.car_owner,
            category=self.suv,
            model=self.x5_model,
            city=self.almaty,
            year=2024,
            color="Black",
            transmission="automatic",
            fuel_type="petrol",
            seats=5,
            mileage_km=8000,
            price_per_day=Decimal("90000.00"),
            currency="KZT",
            pickup_address="Almaty, Dostyk 50",
            status="active",
        )
        self.car_other_city = Car.objects.create(
            owner=self.car_owner,
            category=self.sedan,
            model=self.camry_model,
            city=self.astana,
            year=2021,
            color="Silver",
            transmission="automatic",
            fuel_type="petrol",
            seats=5,
            mileage_km=40000,
            price_per_day=Decimal("25000.00"),
            currency="KZT",
            pickup_address="Astana, Mangilik El 1",
            status="active",
        )
        self.car_inactive = Car.objects.create(
            owner=self.car_owner,
            category=self.suv,
            model=self.rav4_model,
            city=self.almaty,
            year=2023,
            color="Gray",
            transmission="automatic",
            fuel_type="hybrid",
            seats=5,
            mileage_km=10000,
            price_per_day=Decimal("28000.00"),
            currency="KZT",
            pickup_address="Almaty, Tole bi 1",
            status="maintenance",
        )

        self.list_url = "/api/matching/v1/preferences"

    def test_anonymous_user_cannot_access(self):
        response = self.client.get(self.list_url)
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_create_list_retrieve_update_and_soft_delete_preference(self):
        self.client.force_authenticate(user=self.user)

        create_resp = self.client.post(
            self.list_url,
            {
                "name": "Almaty Toyota SUV",
                "city": str(self.almaty.pk),
                "category": str(self.suv.pk),
                "brand": str(self.toyota.pk),
                "min_daily_price": "20000.00",
                "max_daily_price": "45000.00",
                "min_year": 2022,
                "min_seats": 5,
                "transmission": "automatic",
                "fuel_type": "hybrid",
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        pref_id = create_resp.data["id"]

        list_resp = self.client.get(self.list_url)
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(list_resp.data["count"], 1)
        self.assertEqual(list_resp.data["pages"], 1)
        self.assertEqual(list_resp.data["page"], 1)
        self.assertEqual(len(list_resp.data["results"]), 1)
        filtered = self.client.get(self.list_url, {"name": "Astana"})
        self.assertEqual(filtered.data["count"], 0)

        detail_url = f"{self.list_url}/{pref_id}"
        detail_resp = self.client.get(detail_url)
        self.assertEqual(detail_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_resp.data["name"], "Almaty Toyota SUV")

        patch_resp = self.client.patch(
            detail_url, {"max_daily_price": "50000.00"}, format="json"
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.data["max_daily_price"], "50000.00")

        del_resp = self.client.delete(detail_url)
        self.assertEqual(del_resp.status_code, status.HTTP_204_NO_CONTENT)
        pref = MatchingPreference.objects.get(pk=pref_id)
        self.assertIsNotNone(pref.deleted_at)
        self.assertEqual(
            self.client.get(detail_url).status_code, status.HTTP_404_NOT_FOUND
        )

        # List cache must be invalidated after soft delete
        list_after_delete = self.client.get(self.list_url)
        self.assertEqual(list_after_delete.data["count"], 0)

    def test_owner_permissions_block_other_users(self):
        pref = MatchingPreference.objects.create(
            user=self.user, name="Private Filter", city=self.almaty
        )
        detail_url = f"{self.list_url}/{pref.pk}"

        self.client.force_authenticate(user=self.other_user)
        self.assertEqual(
            self.client.get(detail_url).status_code, status.HTTP_403_FORBIDDEN
        )
        self.assertEqual(
            self.client.patch(detail_url, {"name": "Hacked"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(detail_url).status_code, status.HTTP_403_FORBIDDEN
        )
        self.assertEqual(
            self.client.get(f"{detail_url}/matches").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(f"{detail_url}/refresh").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        list_resp = self.client.get(self.list_url)
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(list_resp.data["count"], 0)

        self.client.force_authenticate(user=self.admin)
        self.assertEqual(self.client.get(detail_url).status_code, status.HTTP_200_OK)

    def test_price_and_duplicate_name_validation(self):
        self.client.force_authenticate(user=self.user)

        bad_price = self.client.post(
            self.list_url,
            {
                "name": "Invalid Price",
                "min_daily_price": "50000.00",
                "max_daily_price": "20000.00",
            },
            format="json",
        )
        self.assertEqual(bad_price.status_code, status.HTTP_400_BAD_REQUEST)

        MatchingPreference.objects.create(user=self.user, name="Duplicate Name")
        dup_resp = self.client.post(
            self.list_url, {"name": "Duplicate Name"}, format="json"
        )
        self.assertEqual(dup_resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_matches_action_filters_cars_and_availability(self):
        pref = MatchingPreference.objects.create(
            user=self.user,
            name="Almaty Budget SUV",
            city=self.almaty,
            category=self.suv,
            brand=self.toyota,
            min_daily_price=Decimal("20000.00"),
            max_daily_price=Decimal("50000.00"),
            min_year=2022,
            min_seats=5,
            transmission="automatic",
            fuel_type="hybrid",
        )
        self.client.force_authenticate(user=self.user)
        matches_url = f"{self.list_url}/{pref.pk}/matches"

        resp = self.client.get(matches_url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["count"], 1)
        self.assertEqual(resp.data["results"][0]["car_id"], str(self.car_match.car_id))

        now = timezone.now()
        starts_at = now + timedelta(days=2)
        ends_at = now + timedelta(days=5)
        AvailabilityBlock.objects.create(
            car=self.car_match,
            starts_at=now + timedelta(days=3),
            ends_at=now + timedelta(days=4),
            reason="maintenance",
        )

        blocked_resp = self.client.get(
            matches_url,
            {"starts_at": starts_at.isoformat(), "ends_at": ends_at.isoformat()},
        )
        self.assertEqual(blocked_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(blocked_resp.data["count"], 0)

    def test_matches_excludes_active_overlapping_orders(self):
        pref = MatchingPreference.objects.create(
            user=self.user,
            name="Astana Sedans",
            city=self.astana,
        )
        now = timezone.now()
        starts_at = now + timedelta(days=1)
        ends_at = now + timedelta(days=3)
        order = RentalOrder.objects.create(
            renter=self.other_user,
            car=self.car_other_city,
            starts_at=starts_at,
            ends_at=ends_at,
            billable_days=2,
            price_per_day=self.car_other_city.price_per_day,
            total_amount=Decimal("50000.00"),
            currency="KZT",
            pickup_location="Astana",
            status=RentalOrder.Status.CONFIRMED,
        )

        self.client.force_authenticate(user=self.user)
        resp = self.client.get(
            f"{self.list_url}/{pref.pk}/matches",
            {"starts_at": starts_at.isoformat(), "ends_at": ends_at.isoformat()},
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["count"], 0)

        order.status = RentalOrder.Status.PENDING
        order.hold_expires_at = now - timedelta(minutes=1)
        order.save(update_fields=["status", "hold_expires_at"])
        cache.clear()
        resp = self.client.get(
            f"{self.list_url}/{pref.pk}/matches",
            {"starts_at": starts_at.isoformat(), "ends_at": ends_at.isoformat()},
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["count"], 1)

    def test_adhoc_search_and_localization(self):
        self.client.force_authenticate(user=self.ru_user)
        resp = self.client.get(
            f"{self.list_url}/search",
            {"city": str(self.almaty.pk), "brand": str(self.toyota.pk)},
            HTTP_ACCEPT_LANGUAGE="ru",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["count"], 1)
        car_data = resp.data["results"][0]
        self.assertEqual(car_data["car_id"], str(self.car_match.car_id))
        self.assertEqual(car_data["city_name"], "Алматы")
        self.assertEqual(car_data["category_name"], "Внедорожник")
        self.assertEqual(car_data["description"], "Чистый гибридный кроссовер")

    def test_refresh_action_and_celery_task(self):
        pref = MatchingPreference.objects.create(
            user=self.user,
            name="Saved Almaty",
            city=self.almaty,
            brand=self.toyota,
        )
        self.client.force_authenticate(user=self.user)
        refresh_resp = self.client.post(f"{self.list_url}/{pref.pk}/refresh")
        self.assertEqual(refresh_resp.status_code, status.HTTP_202_ACCEPTED)

        summary = safe_cache_get(preference_summary_key(pref.pk))
        self.assertIsNotNone(summary)
        self.assertEqual(summary["matched_count"], 1)
        self.assertEqual(summary["top_car_ids"], [str(self.car_match.car_id)])

        cache.clear()
        refreshed_count = refresh_saved_matches()
        self.assertEqual(refreshed_count, 1)
        self.assertEqual(
            safe_cache_get(preference_summary_key(pref.pk))["matched_count"], 1
        )

    def test_admin_form_validation(self):
        form = MatchingPreferenceAdminForm(
            data={
                "user": self.user.pk,
                "name": "Bad Admin Form",
                "min_daily_price": "50000.00",
                "max_daily_price": "10000.00",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("max_daily_price", form.errors)

    def test_generate_matching_preferences_command(self):
        out = StringIO()
        call_command("generate_matching_preferences", "--count", "5", stdout=out)
        self.assertEqual(MatchingPreference.objects.count(), 5)
        self.assertIn("Successfully created 5 matching preferences.", out.getvalue())

        with self.assertRaises(CommandError):
            call_command("generate_matching_preferences", "--count", "0")
