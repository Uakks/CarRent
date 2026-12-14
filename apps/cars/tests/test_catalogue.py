# Python modules
from io import StringIO

# Django modules
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

# Django REST Framework
from rest_framework.response import Response as DRFResponse
from rest_framework.test import APITestCase

# Project modules
from apps.cars.models import (
    Brand,
    Car,
    CarModel,
    City,
)
from apps.categories.models import Category
from apps.users.models import CustomUser


class CatalogueAPITests(APITestCase):
    """
    Tests of brands, car models and cities endpoints.
    """

    @classmethod
    def setUpTestData(cls) -> None:
        """Create users and catalogue references once for all tests."""
        cls.user: CustomUser = CustomUser.objects.create_user(
            email="user@example.com",
            password="StrongPass123!",
        )
        cls.staff: CustomUser = CustomUser.objects.create_user(
            email="staff@example.com",
            password="StrongPass123!",
            is_staff=True,
        )
        cls.toyota: Brand = Brand.objects.create(name="Toyota")
        cls.kia: Brand = Brand.objects.create(name="Kia")
        cls.camry: CarModel = CarModel.objects.create(brand=cls.toyota, name="Camry")
        cls.rio: CarModel = CarModel.objects.create(brand=cls.kia, name="Rio")
        cls.almaty: City = City.objects.create(
            slug="almaty",
            name_en="Almaty",
            name_ru="Алматы",
            name_kk="Алматы",
        )

    def test_everyone_can_read_catalogue(self) -> None:
        """Lists are public, paginated and searchable."""
        response: DRFResponse = self.client.get(reverse("brand-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["name"] for row in response.data["results"]], ["Kia", "Toyota"]
        )

        response = self.client.get(
            reverse("carmodel-list"), {"brand": str(self.toyota.pk)}
        )
        self.assertEqual([row["name"] for row in response.data["results"]], ["Camry"])
        self.assertEqual(response.data["results"][0]["brand_name"], "Toyota")

        response = self.client.get(reverse("carmodel-list"), {"search": "kia"})
        self.assertEqual([row["name"] for row in response.data["results"]], ["Rio"])

        response = self.client.get(reverse("city-list"), HTTP_ACCEPT_LANGUAGE="ru")
        self.assertEqual(response.data["results"][0]["name"], "Алматы")

        response = self.client.get(reverse("city-detail", args=[self.almaty.pk]))
        self.assertEqual(response.data["slug"], "almaty")

    def test_only_staff_can_change_catalogue(self) -> None:
        """Regular users get 403, staff can create, update and delete."""
        url: str = reverse("brand-list")

        self.client.force_authenticate(self.user)
        self.assertEqual(
            self.client.post(url, {"name": "BMW"}, format="json").status_code, 403
        )

        self.client.force_authenticate(self.staff)
        response: DRFResponse = self.client.post(url, {"name": " BMW "}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["name"], "BMW")

        detail_url: str = reverse("brand-detail", args=[response.data["id"]])
        response = self.client.patch(detail_url, {"name": "BMW Group"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.client.delete(detail_url).status_code, 204)
        self.assertEqual(self.client.get(detail_url).status_code, 404)

    def test_duplicate_names_are_rejected(self) -> None:
        """Brand names are unique, model names are unique within a brand."""
        self.client.force_authenticate(self.staff)
        self.assertEqual(
            self.client.post(
                reverse("brand-list"), {"name": "toyota"}, format="json"
            ).status_code,
            400,
        )
        url: str = reverse("carmodel-list")
        self.assertEqual(
            self.client.post(
                url, {"brand": str(self.toyota.pk), "name": "camry"}, format="json"
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                url, {"brand": str(self.kia.pk), "name": "Camry"}, format="json"
            ).status_code,
            201,
        )

    def test_references_in_use_cannot_be_deleted(self) -> None:
        """Brands with models, models and cities with cars can't be deleted."""
        Car.objects.create(
            owner=self.user,
            category=Category.objects.create(
                slug="sedan", name_en="Sedan", name_ru="Седан", name_kk="Седан"
            ),
            model=self.camry,
            city=self.almaty,
            year=2022,
            color="white",
            transmission=Car.Transmission.AUTOMATIC,
            fuel_type=Car.FuelType.PETROL,
            seats=5,
            mileage_km=1000,
            price_per_day="10000.00",
            currency="KZT",
            pickup_address="Street 1",
        )
        self.client.force_authenticate(self.staff)
        self.assertEqual(
            self.client.delete(
                reverse("brand-detail", args=[self.toyota.pk])
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.delete(
                reverse("carmodel-detail", args=[self.camry.pk])
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.delete(
                reverse("city-detail", args=[self.almaty.pk])
            ).status_code,
            400,
        )

        # A deleted brand name can be used again
        self.assertEqual(
            self.client.delete(
                reverse("carmodel-detail", args=[self.rio.pk])
            ).status_code,
            204,
        )
        self.assertEqual(
            self.client.delete(reverse("brand-detail", args=[self.kia.pk])).status_code,
            204,
        )
        self.assertEqual(
            self.client.post(
                reverse("brand-list"), {"name": "Kia"}, format="json"
            ).status_code,
            201,
        )


class GenerateCarsCommandTests(APITestCase):
    """
    Tests of the generatecars management command.
    """

    def test_command_requires_users(self) -> None:
        """Without users the command fails with CommandError."""
        with self.assertRaises(CommandError):
            call_command("generatecars", "--cars", "3", stdout=StringIO())

    def test_command_creates_cars_and_references(self) -> None:
        """The command creates references once and the requested number of cars."""
        owner: CustomUser = CustomUser.objects.create_user(
            email="owner@example.com",
            password="StrongPass123!",
        )
        out: StringIO = StringIO()
        call_command(
            "generatecars", "--cars", "20", "--owner-email", owner.email, stdout=out
        )
        call_command("generatecars", "--cars", "5", stdout=StringIO())

        self.assertIn("Created 20 cars", out.getvalue())
        self.assertEqual(Car.objects.filter(owner=owner).count(), 25)
        self.assertEqual(Brand.objects.filter(name="Toyota").count(), 1)
        vins: list[str] = list(Car.objects.values_list("vin", flat=True))
        self.assertEqual(len(vins), len(set(vins)))
