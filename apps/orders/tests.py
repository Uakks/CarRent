from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.cars.models import Brand, Car, CarModel, City
from apps.categories.models import Category

from .models import RentalOrder
from .tasks import expire_holds


def create_car(owner):
    return Car.objects.create(
        owner=owner,
        category=Category.objects.create(
            slug="sedan", name_en="Sedan", name_ru="Седан", name_kk="Седан"
        ),
        model=CarModel.objects.create(
            brand=Brand.objects.create(name="Toyota"), name="Corolla"
        ),
        city=City.objects.create(
            slug="almaty", name_en="Almaty", name_ru="Алматы", name_kk="Алматы"
        ),
        year=2020,
        color="black",
        transmission="automatic",
        fuel_type="petrol",
        seats=5,
        mileage_km=1000,
        price_per_day=Decimal("25000.00"),
        currency="KZT",
        pickup_address="Airport",
    )


def create_order(
    renter, car, starts_at, status=RentalOrder.Status.PENDING, hold_expires_at=None
):
    return RentalOrder.objects.create(
        renter=renter,
        car=car,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(days=1),
        billable_days=1,
        price_per_day=car.price_per_day,
        total_amount=car.price_per_day,
        currency=car.currency,
        pickup_location="Airport",
        status=status,
        hold_expires_at=hold_expires_at,
    )


class RentalOrderApiTest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.owner = User.objects.create_user(email="owner@example.test")
        cls.renter = User.objects.create_user(email="renter@example.test")
        cls.stranger = User.objects.create_user(email="stranger@example.test")
        cls.car = create_car(cls.owner)

    def post_order(self, hours=60, shift=timedelta(days=1)):
        starts_at = timezone.now() + shift
        return self.client.post(
            reverse("order-list"),
            {
                "car": str(self.car.pk),
                "starts_at": starts_at.isoformat(),
                "ends_at": (starts_at + timedelta(hours=hours)).isoformat(),
            },
            format="json",
        )

    def test_create_calculates_price(self):
        self.client.force_authenticate(self.renter)
        response = self.post_order(hours=60)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["billable_days"], 3)
        self.assertEqual(Decimal(response.data["total_amount"]), Decimal("75000.00"))

    def test_overlap_and_own_car_rejected(self):
        self.client.force_authenticate(self.renter)
        self.post_order()
        self.assertEqual(
            self.post_order(shift=timedelta(days=1, hours=12)).status_code, 400
        )
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.post_order(shift=timedelta(days=10)).status_code, 400)

    def test_list_only_participants(self):
        create_order(self.renter, self.car, timezone.now())
        for user, count in ((self.renter, 1), (self.owner, 1), (self.stranger, 0)):
            self.client.force_authenticate(user)
            self.assertEqual(
                self.client.get(reverse("order-list")).data["count"], count
            )

    def test_transitions(self):
        order = create_order(
            self.renter, self.car, timezone.now(), RentalOrder.Status.CONFIRMED
        )
        self.client.force_authenticate(self.renter)
        self.assertEqual(
            self.client.post(reverse("order-start", args=[order.pk])).status_code, 403
        )
        self.client.force_authenticate(self.owner)
        self.assertEqual(
            self.client.post(reverse("order-start", args=[order.pk])).data["status"],
            "active",
        )
        self.assertEqual(
            self.client.post(reverse("order-cancel", args=[order.pk])).status_code, 400
        )

    def test_expire_holds(self):
        order = create_order(
            self.renter,
            self.car,
            timezone.now(),
            hold_expires_at=timezone.now() - timedelta(minutes=1),
        )
        self.assertEqual(expire_holds(), 1)
        order.refresh_from_db()
        self.assertEqual(order.status, RentalOrder.Status.EXPIRED)
