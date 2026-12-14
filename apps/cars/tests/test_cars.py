# Python modules
from datetime import (
    datetime,
    timedelta,
)
from decimal import Decimal
from typing import Any

# Django modules
from django.core.cache import cache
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
from apps.cars.services import car_summary_key
from apps.categories.models import Category
from apps.orders.models import RentalOrder
from apps.users.models import CustomUser


class CarAPITests(APITestCase):
    """
    Tests of the Car endpoints (/api/cars/v1/cars).
    """

    @classmethod
    def setUpTestData(cls) -> None:
        """Create users, catalogue references and cars once for all tests."""
        cls.owner: CustomUser = CustomUser.objects.create_user(
            email="owner@example.com",
            password="StrongPass123!",
        )
        cls.other_user: CustomUser = CustomUser.objects.create_user(
            email="other@example.com",
            password="StrongPass123!",
        )
        cls.staff: CustomUser = CustomUser.objects.create_user(
            email="staff@example.com",
            password="StrongPass123!",
            is_staff=True,
        )
        cls.category: Category = Category.objects.create(
            slug="economy",
            name_en="Economy",
            name_ru="Эконом",
            name_kk="Үнем",
        )
        cls.almaty: City = City.objects.create(
            slug="almaty",
            name_en="Almaty",
            name_ru="Алматы",
            name_kk="Алматы",
        )
        cls.astana: City = City.objects.create(
            slug="astana",
            name_en="Astana",
            name_ru="Астана",
            name_kk="Астана",
        )
        toyota: Brand = Brand.objects.create(name="Toyota")
        cls.camry: CarModel = CarModel.objects.create(brand=toyota, name="Camry")
        cls.prius: CarModel = CarModel.objects.create(brand=toyota, name="Prius")

        cls.car: Car = cls.create_car(
            model=cls.camry,
            city=cls.almaty,
            price_per_day=Decimal("20000.00"),
            vin="11111111111111111",
            description_en="Comfortable sedan",
            description_ru="Комфортный седан",
        )
        cls.cheap_car: Car = cls.create_car(
            model=cls.prius,
            city=cls.astana,
            price_per_day=Decimal("10000.00"),
        )
        cls.inactive_car: Car = cls.create_car(
            model=cls.prius,
            city=cls.almaty,
            price_per_day=Decimal("15000.00"),
            status=Car.Status.INACTIVE,
        )

    @classmethod
    def create_car(cls, **kwargs: Any) -> Car:
        """Create a car with default values."""
        data: dict[str, Any] = {
            "owner": cls.owner,
            "category": cls.category,
            "year": 2023,
            "color": "white",
            "transmission": Car.Transmission.AUTOMATIC,
            "fuel_type": Car.FuelType.PETROL,
            "seats": 5,
            "mileage_km": 20000,
            "currency": "KZT",
            "pickup_address": "Private pickup address",
            **kwargs,
        }
        return Car.objects.create(**data)

    def setUp(self) -> None:
        """Clear the cache before every test."""
        cache.clear()

    def create_order(
        self, car: Car, starts_at: datetime, ends_at: datetime
    ) -> RentalOrder:
        """Create a confirmed rental order for the car."""
        return RentalOrder.objects.create(
            renter=self.other_user,
            car=car,
            starts_at=starts_at,
            ends_at=ends_at,
            billable_days=1,
            price_per_day=car.price_per_day,
            total_amount=car.price_per_day,
            currency=car.currency,
            pickup_location=car.pickup_address,
            status=RentalOrder.Status.CONFIRMED,
        )

    def create_payload(self, **kwargs: Any) -> dict[str, Any]:
        """Get valid payload to create a car."""
        return {
            "category": str(self.category.pk),
            "model": str(self.camry.pk),
            "city": str(self.almaty.pk),
            "year": 2022,
            "color": "black",
            "transmission": "manual",
            "fuel_type": "diesel",
            "seats": 5,
            "mileage_km": 1000,
            "price_per_day": "15000.00",
            "currency": "kzt",
            "pickup_address": "Abay ave 1",
            **kwargs,
        }

    # ----------------------------------------------
    # List
    #
    def test_list_returns_only_active_cars_paginated(self) -> None:
        """List shows only active cars, ordered by price, in the paginated format."""
        response: DRFResponse = self.client.get(reverse("car-list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(response.data["page"], 1)
        ids: list[str] = [car["car_id"] for car in response.data["results"]]
        self.assertEqual(ids, [str(self.cheap_car.pk), str(self.car.pk)])
        self.assertNotIn("vin", response.data["results"][0])

    def test_list_filters(self) -> None:
        """Filters by city, price range and search text."""
        url: str = reverse("car-list")

        response: DRFResponse = self.client.get(url, {"city": str(self.almaty.pk)})
        self.assertEqual(
            [car["car_id"] for car in response.data["results"]], [str(self.car.pk)]
        )

        response = self.client.get(url, {"min_price": "12000", "max_price": "30000"})
        self.assertEqual(response.data["count"], 1)

        response = self.client.get(url, {"search": "prius"})
        self.assertEqual(
            [car["car_id"] for car in response.data["results"]],
            [str(self.cheap_car.pk)],
        )

        response = self.client.get(url, {"ordering": "-price_per_day"})
        self.assertEqual(response.data["results"][0]["car_id"], str(self.car.pk))

    def test_list_rejects_invalid_filters(self) -> None:
        """Invalid filters return 400."""
        url: str = reverse("car-list")
        self.assertEqual(
            self.client.get(url, {"min_price": "500", "max_price": "100"}).status_code,
            400,
        )
        self.assertEqual(self.client.get(url, {"city": "not-uuid"}).status_code, 400)
        self.assertEqual(self.client.get(url, {"ordering": "owner"}).status_code, 400)

    def test_list_cache_is_invalidated_after_create(self) -> None:
        """A cached list page is refreshed when a new car is created."""
        url: str = reverse("car-list")
        self.assertEqual(self.client.get(url).data["count"], 2)

        self.client.force_authenticate(self.other_user)
        with self.captureOnCommitCallbacks(execute=True):
            response: DRFResponse = self.client.post(
                url, self.create_payload(), format="json"
            )
        self.assertEqual(response.status_code, 201, response.data)

        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(url).data["count"], 3)

    # ----------------------------------------------
    # Retrieve
    #
    def test_retrieve_hides_private_fields_and_is_localized(self) -> None:
        """Strangers don't see private fields; texts follow Accept-Language."""
        url: str = reverse("car-detail", args=[self.car.pk])

        response: DRFResponse = self.client.get(url, HTTP_ACCEPT_LANGUAGE="ru")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["description"], "Комфортный седан")
        self.assertEqual(response.data["city_name"], "Алматы")
        self.assertEqual(response.data["transmission_label"], "Автоматическая")
        self.assertNotIn("vin", response.data)
        self.assertNotIn("pickup_address", response.data)
        self.assertNotIn("owner", response.data)

        self.client.force_authenticate(self.owner)
        response = self.client.get(url)
        self.assertEqual(response.data["vin"], self.car.vin)
        self.assertEqual(response.data["pickup_address"], self.car.pickup_address)

    def test_retrieve_inactive_car_only_for_owner(self) -> None:
        """Inactive car is hidden from other users."""
        url: str = reverse("car-detail", args=[self.inactive_car.pk])
        self.assertEqual(self.client.get(url).status_code, 404)

        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_retrieve_invalid_or_unknown_id(self) -> None:
        """Invalid UUID returns 400, unknown returns 404."""
        self.assertEqual(
            self.client.get(reverse("car-detail", args=["123"])).status_code, 400
        )
        self.assertEqual(
            self.client.get(
                reverse("car-detail", args=["00000000-0000-0000-0000-000000000000"])
            ).status_code,
            404,
        )

    # ----------------------------------------------
    # Create / update / delete
    #
    def test_create_requires_authentication(self) -> None:
        """Anonymous users can't create cars."""
        response: DRFResponse = self.client.post(
            reverse("car-list"), self.create_payload(), format="json"
        )
        self.assertIn(response.status_code, (401, 403))

    def test_create_sets_owner_and_normalizes_data(self) -> None:
        """The owner is the current user; currency is upper-cased."""
        self.client.force_authenticate(self.other_user)
        response: DRFResponse = self.client.post(
            reverse("car-list"),
            self.create_payload(owner=str(self.owner.pk)),
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        car: Car = Car.objects.get(pk=response.data["car_id"])
        self.assertEqual(car.owner, self.other_user)
        self.assertEqual(car.currency, "KZT")

    def test_create_validates_fields(self) -> None:
        """Wrong year, seats and choices return 400."""
        self.client.force_authenticate(self.other_user)
        response: DRFResponse = self.client.post(
            reverse("car-list"),
            self.create_payload(year=1800, seats=0, fuel_type="steam"),
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("year", response.data)
        self.assertIn("seats", response.data)
        self.assertIn("fuel_type", response.data)

    def test_only_owner_or_staff_can_update(self) -> None:
        """Other users get 403, the owner and staff can update."""
        url: str = reverse("car-detail", args=[self.car.pk])

        self.client.force_authenticate(self.other_user)
        self.assertEqual(
            self.client.patch(url, {"color": "red"}, format="json").status_code, 403
        )

        self.client.force_authenticate(self.owner)
        response: DRFResponse = self.client.patch(url, {"color": "red"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["color"], "red")

        self.client.force_authenticate(self.staff)
        self.assertEqual(
            self.client.patch(url, {"seats": 4}, format="json").status_code, 200
        )

    def test_car_with_open_order_cannot_be_deactivated_or_deleted(self) -> None:
        """Open rental orders protect the car from deactivation and deletion."""
        starts_at: datetime = timezone.now() + timedelta(days=1)
        self.create_order(self.car, starts_at, starts_at + timedelta(days=1))
        url: str = reverse("car-detail", args=[self.car.pk])

        self.client.force_authenticate(self.owner)
        self.assertEqual(
            self.client.patch(url, {"status": "inactive"}, format="json").status_code,
            400,
        )
        self.assertEqual(self.client.delete(url).status_code, 400)

    def test_delete_is_soft(self) -> None:
        """Deleted car stays in the database but is not returned anymore."""
        url: str = reverse("car-detail", args=[self.cheap_car.pk])

        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertTrue(
            Car.objects.filter(pk=self.cheap_car.pk, deleted_at__isnull=False).exists()
        )

    def test_mine_returns_own_cars_including_inactive(self) -> None:
        """mine lists all cars of the current user."""
        self.client.force_authenticate(self.owner)
        response: DRFResponse = self.client.get(reverse("car-mine"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 3)

        response = self.client.get(reverse("car-mine"), {"status": "inactive"})
        self.assertEqual(
            [car["car_id"] for car in response.data["results"]],
            [str(self.inactive_car.pk)],
        )

        self.client.force_authenticate(self.other_user)
        self.assertEqual(self.client.get(reverse("car-mine")).data["count"], 0)

    # ----------------------------------------------
    # Availability and summary
    #
    def test_availability_respects_orders_and_blocks(self) -> None:
        """Cars with overlapping orders or blocks are not available."""
        starts_at: datetime = timezone.now() + timedelta(days=2)
        ends_at: datetime = starts_at + timedelta(days=1)
        window: dict[str, str] = {
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat(),
        }
        self.create_order(self.car, starts_at, ends_at)
        AvailabilityBlock.objects.create(
            car=self.cheap_car,
            starts_at=starts_at - timedelta(hours=1),
            ends_at=starts_at + timedelta(hours=1),
            reason="Repair",
        )

        response: DRFResponse = self.client.get(
            reverse("car-availability", args=[self.car.pk]), window
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["available"])
        self.assertEqual(
            self.client.get(reverse("car-available"), window).data["count"], 0
        )

        later: dict[str, str] = {
            "starts_at": (ends_at + timedelta(days=1)).isoformat(),
            "ends_at": (ends_at + timedelta(days=2)).isoformat(),
        }
        self.assertEqual(
            self.client.get(reverse("car-available"), later).data["count"], 2
        )

    def test_availability_requires_valid_period(self) -> None:
        """Period without dates or with end before start returns 400."""
        url: str = reverse("car-available")
        now: datetime = timezone.now()
        self.assertEqual(self.client.get(url).status_code, 400)
        self.assertEqual(
            self.client.get(
                url, {"starts_at": now.isoformat(), "ends_at": now.isoformat()}
            ).status_code,
            400,
        )

    def test_summary_for_owner_only_and_refresh_runs_on_commit(self) -> None:
        """Summary is private; refresh is queued after commit and fills the cache."""
        summary_url: str = reverse("car-summary", args=[self.car.pk])
        refresh_url: str = reverse("car-refresh_summary", args=[self.car.pk])

        self.client.force_authenticate(self.other_user)
        self.assertEqual(self.client.get(summary_url).status_code, 403)
        self.assertEqual(self.client.post(refresh_url).status_code, 403)

        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(summary_url).data["photo_count"], 0)

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            response: DRFResponse = self.client.post(refresh_url)
            self.assertEqual(response.status_code, 202)
            self.assertIsNone(cache.get(car_summary_key(self.car.pk)))
        self.assertEqual(len(callbacks), 1)
        self.assertEqual(cache.get(car_summary_key(self.car.pk))["rental_count"], 0)
