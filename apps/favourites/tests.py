# Python modules
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from typing import Any

# Django modules
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

# Django REST Framework
from rest_framework.response import Response as DRFResponse
from rest_framework.test import APITestCase

# Project modules
from apps.cars.models import (
    AvailabilityBlock,
    Brand,
    Car,
    CarModel,
    City,
)
from apps.categories.models import Category
from apps.favourites.models import Favourite
from apps.favourites.tasks import (
    refresh_favourite_availability,
    update_favourite_availability,
)
from apps.users.models import CustomUser


class FavouriteAPITests(APITestCase):
    """
    Tests of the Favourite endpoints (/api/favourites/v1/favourites).
    """

    @classmethod
    def setUpTestData(cls) -> None:
        """Create users and cars once for all tests."""
        cls.user: CustomUser = CustomUser.objects.create_user(
            email="renter@example.com",
            password="StrongPass123!",
        )
        cls.other_user: CustomUser = CustomUser.objects.create_user(
            email="other@example.com",
            password="StrongPass123!",
        )
        cls.owner: CustomUser = CustomUser.objects.create_user(
            email="owner@example.com",
            password="StrongPass123!",
        )
        category: Category = Category.objects.create(
            slug="sedan",
            name_en="Sedan",
            name_ru="Седан",
            name_kk="Седан",
        )
        city: City = City.objects.create(
            slug="almaty",
            name_en="Almaty",
            name_ru="Алматы",
            name_kk="Алматы",
        )
        car_model: CarModel = CarModel.objects.create(
            brand=Brand.objects.create(name="Toyota"),
            name="Camry",
        )
        car_data: dict[str, Any] = {
            "owner": cls.owner,
            "category": category,
            "model": car_model,
            "city": city,
            "year": 2023,
            "color": "white",
            "transmission": Car.Transmission.AUTOMATIC,
            "fuel_type": Car.FuelType.PETROL,
            "seats": 5,
            "mileage_km": 25000,
            "price_per_day": Decimal("20000.00"),
            "currency": "KZT",
            "pickup_address": "Airport",
        }
        cls.car: Car = Car.objects.create(**car_data)
        cls.second_car: Car = Car.objects.create(**car_data)
        cls.inactive_car: Car = Car.objects.create(
            **{**car_data, "status": Car.Status.INACTIVE}
        )

    def setUp(self) -> None:
        """Authenticate as the main user."""
        self.client.force_authenticate(self.user)
        self.list_url: str = reverse("favourite-list")

    def add(self, car: Car) -> DRFResponse:
        """Add the car to favourites, running on_commit callbacks."""
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(self.list_url, {"car": str(car.pk)}, format="json")

    # ----------------------------------------------
    # Create / list
    #
    def test_requires_authentication(self) -> None:
        """Anonymous users get 401/403."""
        self.client.force_authenticate(None)
        self.assertIn(self.client.get(self.list_url).status_code, (401, 403))
        self.assertIn(self.add(self.car).status_code, (401, 403))

    def test_add_and_list_own_favourites(self) -> None:
        """Added favourite belongs to the current user and appears in the list."""
        response: DRFResponse = self.add(self.car)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["car"]["car_id"], str(self.car.pk))

        favourite: Favourite = Favourite.objects.get()
        self.assertEqual(favourite.user, self.user)
        # The Celery task ran after commit (eager in tests)
        self.assertTrue(favourite.availability_snapshot)

        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        filtered = self.client.get(self.list_url, {"car": str(self.second_car.pk)})
        self.assertEqual(filtered.data["count"], 0)
        invalid = self.client.get(self.list_url, {"car": "invalid"})
        self.assertEqual(invalid.status_code, 400)

        self.client.force_authenticate(self.other_user)
        self.assertEqual(self.client.get(self.list_url).data["count"], 0)

    def test_cannot_add_twice_or_add_inactive_car(self) -> None:
        """Duplicate and inactive cars return 400."""
        self.assertEqual(self.add(self.car).status_code, 201)
        self.assertEqual(self.add(self.car).status_code, 400)
        self.assertEqual(self.add(self.inactive_car).status_code, 400)
        response: DRFResponse = self.client.post(
            self.list_url, {"car": "bad"}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_delete_and_add_again_restores_the_same_row(self) -> None:
        """Soft deleted favourite is restored instead of creating a new row."""
        favourite_id: str = self.add(self.car).data["id"]
        detail_url: str = reverse("favourite-detail", args=[favourite_id])

        self.assertEqual(self.client.delete(detail_url).status_code, 204)
        self.assertEqual(self.client.get(self.list_url).data["count"], 0)
        self.assertEqual(self.client.get(detail_url).status_code, 404)

        response: DRFResponse = self.add(self.car)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["id"], favourite_id)
        self.assertEqual(Favourite.objects.count(), 1)

    def test_other_users_cannot_access_favourite(self) -> None:
        """Other users get 403 on retrieve, delete and refresh."""
        favourite_id: str = self.add(self.car).data["id"]

        self.client.force_authenticate(self.other_user)
        self.assertEqual(
            self.client.get(
                reverse("favourite-detail", args=[favourite_id])
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.delete(
                reverse("favourite-detail", args=[favourite_id])
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("favourite-refresh_availability", args=[favourite_id])
            ).status_code,
            403,
        )
        self.assertTrue(
            Favourite.objects.filter(pk=favourite_id, deleted_at__isnull=True).exists()
        )

    def test_deleted_car_disappears_from_favourites(self) -> None:
        """Favourites of soft deleted cars are not listed."""
        self.add(self.car)
        self.add(self.second_car)
        self.second_car.delete()
        self.assertEqual(self.client.get(self.list_url).data["count"], 1)

    # ----------------------------------------------
    # Toggle / available / refresh
    #
    def test_toggle_adds_and_removes(self) -> None:
        """toggle works like a heart button."""
        url: str = reverse("favourite-toggle")
        payload: dict[str, str] = {"car": str(self.car.pk)}

        with self.captureOnCommitCallbacks(execute=True):
            response: DRFResponse = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["is_favourite"])

        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["is_favourite"])
        self.assertEqual(self.client.get(self.list_url).data["count"], 0)

    def test_available_and_snapshot_follow_availability_blocks(self) -> None:
        """Blocked cars are excluded from available; tasks update snapshots."""
        self.add(self.car)
        self.add(self.second_car)
        now = timezone.now()
        AvailabilityBlock.objects.create(
            car=self.second_car,
            starts_at=now - timedelta(days=1),
            ends_at=now + timedelta(days=1),
            reason="Maintenance",
        )

        response: DRFResponse = self.client.get(reverse("favourite-available"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["car"]["car_id"] for row in response.data["results"]],
            [str(self.car.pk)],
        )

        self.assertEqual(refresh_favourite_availability(), 2)
        self.assertFalse(
            Favourite.objects.get(car=self.second_car).availability_snapshot
        )
        self.assertTrue(Favourite.objects.get(car=self.car).availability_snapshot)

    def test_refresh_availability_is_queued_on_commit(self) -> None:
        """refresh-availability returns 202 and updates the snapshot after commit."""
        favourite_id: str = self.add(self.car).data["id"]
        Favourite.objects.filter(pk=favourite_id).update(availability_checked_at=None)

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            response: DRFResponse = self.client.post(
                reverse("favourite-refresh_availability", args=[favourite_id])
            )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(len(callbacks), 1)
        self.assertIsNotNone(
            Favourite.objects.get(pk=favourite_id).availability_checked_at
        )
        self.assertEqual(update_favourite_availability(favourite_id), 1)

    # ----------------------------------------------
    # Management command
    #
    def test_generatefavourites_command(self) -> None:
        """The command creates favourites without duplicates."""
        out: StringIO = StringIO()
        call_command("generatefavourites", "--max-per-user", "2", stdout=out)
        self.assertIn("Created", out.getvalue())

        call_command("generatefavourites", "--max-per-user", "2", stdout=StringIO())
        pairs: list[tuple[Any, Any]] = list(
            Favourite.objects.values_list("user_id", "car_id")
        )
        self.assertEqual(len(pairs), len(set(pairs)))
        self.assertFalse(Favourite.objects.filter(car=self.inactive_car).exists())
