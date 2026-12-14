# Python modules
import shutil
import tempfile
from datetime import (
    datetime,
    timedelta,
)
from typing import Any

# Django modules
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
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
    CarPhoto,
    City,
)
from apps.categories.models import Category
from apps.orders.models import RentalOrder
from apps.users.models import CustomUser


TEMP_MEDIA_ROOT: str = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class CarMediaAPITests(APITestCase):
    """
    Tests of car photos and availability blocks endpoints.
    """

    @classmethod
    def setUpTestData(cls) -> None:
        """Create users and a car once for all tests."""
        cls.owner: CustomUser = CustomUser.objects.create_user(
            email="owner@example.com",
            password="StrongPass123!",
        )
        cls.other_user: CustomUser = CustomUser.objects.create_user(
            email="other@example.com",
            password="StrongPass123!",
        )
        cls.car: Car = Car.objects.create(
            owner=cls.owner,
            category=Category.objects.create(
                slug="sedan", name_en="Sedan", name_ru="Седан", name_kk="Седан"
            ),
            model=CarModel.objects.create(
                brand=Brand.objects.create(name="Toyota"), name="Camry"
            ),
            city=City.objects.create(
                slug="almaty", name_en="Almaty", name_ru="Алматы", name_kk="Алматы"
            ),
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

    @classmethod
    def tearDownClass(cls) -> None:
        """Remove uploaded test files."""
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA_ROOT, ignore_errors=True)

    def photo_payload(self, position: int, name: str = "car.jpg") -> dict[str, Any]:
        """Get multipart payload for a photo upload."""
        return {
            "car": str(self.car.pk),
            "image": SimpleUploadedFile(
                name, b"image bytes", content_type="image/jpeg"
            ),
            "position": position,
        }

    # ----------------------------------------------
    # Photos
    #
    def test_owner_uploads_and_everyone_sees_photos(self) -> None:
        """The owner uploads photos, the list is public and ordered by position."""
        url: str = reverse("carphoto-list")

        self.client.force_authenticate(self.owner)
        self.assertEqual(
            self.client.post(
                url, self.photo_payload(2), format="multipart"
            ).status_code,
            201,
        )
        self.assertEqual(
            self.client.post(
                url, self.photo_payload(1), format="multipart"
            ).status_code,
            201,
        )

        self.client.force_authenticate(None)
        response: DRFResponse = self.client.get(url, {"car": str(self.car.pk)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["position"] for row in response.data], [1, 2])
        self.assertEqual(self.client.get(url).status_code, 400)

    def test_photo_rules(self) -> None:
        """Strangers can't upload; positions are unique; bad extensions are rejected."""
        url: str = reverse("carphoto-list")

        self.client.force_authenticate(self.other_user)
        self.assertEqual(
            self.client.post(
                url, self.photo_payload(1), format="multipart"
            ).status_code,
            403,
        )

        self.client.force_authenticate(self.owner)
        photo_id: str = self.client.post(
            url, self.photo_payload(1), format="multipart"
        ).data["id"]
        self.assertEqual(
            self.client.post(
                url, self.photo_payload(1), format="multipart"
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                url, self.photo_payload(3, name="virus.exe"), format="multipart"
            ).status_code,
            400,
        )

        detail_url: str = reverse("carphoto-detail", args=[photo_id])
        self.assertEqual(
            self.client.patch(detail_url, {"position": 5}, format="json").status_code,
            200,
        )

        self.client.force_authenticate(self.other_user)
        self.assertEqual(self.client.delete(detail_url).status_code, 403)

        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.delete(detail_url).status_code, 204)
        # The position of a deleted photo can be used again
        self.assertEqual(
            self.client.post(
                url, self.photo_payload(5), format="multipart"
            ).status_code,
            201,
        )
        self.assertEqual(CarPhoto.objects.filter(car=self.car, position=5).count(), 2)

    # ----------------------------------------------
    # Availability blocks
    #
    def block_payload(self, starts_at: datetime, days: int = 1) -> dict[str, str]:
        """Get payload for an availability block."""
        return {
            "car": str(self.car.pk),
            "starts_at": starts_at.isoformat(),
            "ends_at": (starts_at + timedelta(days=days)).isoformat(),
            "reason": "Repair",
        }

    def test_blocks_are_private_and_cannot_overlap(self) -> None:
        """Only the owner manages blocks; overlaps with orders and blocks are rejected."""
        url: str = reverse("availabilityblock-list")
        start: datetime = timezone.now() + timedelta(days=3)

        self.client.force_authenticate(self.other_user)
        self.assertEqual(
            self.client.post(url, self.block_payload(start), format="json").status_code,
            403,
        )

        self.client.force_authenticate(self.owner)
        response: DRFResponse = self.client.post(
            url, self.block_payload(start), format="json"
        )
        self.assertEqual(response.status_code, 201, response.data)
        block_id: str = response.data["id"]

        # Overlaps the first block
        self.assertEqual(
            self.client.post(
                url, self.block_payload(start + timedelta(hours=12)), format="json"
            ).status_code,
            400,
        )

        # Overlaps a rental order
        order_start: datetime = start + timedelta(days=5)
        RentalOrder.objects.create(
            renter=self.other_user,
            car=self.car,
            starts_at=order_start,
            ends_at=order_start + timedelta(days=1),
            billable_days=1,
            price_per_day="10000.00",
            total_amount="10000.00",
            currency="KZT",
            pickup_location="Street 1",
            status=RentalOrder.Status.CONFIRMED,
        )
        self.assertEqual(
            self.client.post(
                url, self.block_payload(order_start), format="json"
            ).status_code,
            400,
        )

        # End before start
        payload: dict[str, str] = self.block_payload(start + timedelta(days=10))
        payload["ends_at"] = payload["starts_at"]
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 400)

        self.assertEqual(self.client.get(url).data["count"], 1)
        self.client.force_authenticate(self.other_user)
        self.assertEqual(self.client.get(url).data["count"], 0)
        detail_url: str = reverse("availabilityblock-detail", args=[block_id])
        self.assertEqual(self.client.get(detail_url).status_code, 403)

        self.client.force_authenticate(self.owner)
        self.assertEqual(
            self.client.patch(
                detail_url, {"reason": "Personal use"}, format="json"
            ).status_code,
            200,
        )
        self.assertEqual(self.client.delete(detail_url).status_code, 204)
        self.assertFalse(
            AvailabilityBlock.objects.filter(
                pk=block_id, deleted_at__isnull=True
            ).exists()
        )
