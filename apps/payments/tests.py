from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.cars.models import Brand, Car, CarModel, City
from apps.categories.models import Category
from apps.orders.models import RentalOrder

from .models import Payment


class PaymentModelTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        driver = get_user_model().objects.create_user(email="driver@example.test")
        brand = Brand.objects.create(name="Toyota")
        car = Car.objects.create(
            owner=driver,
            category=Category.objects.create(
                slug="sedan", name_en="Sedan", name_ru="Седан", name_kk="Седан"
            ),
            model=CarModel.objects.create(brand=brand, name="Corolla"),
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
        starts_at = timezone.now()
        cls.order = RentalOrder.objects.create(
            renter=driver,
            car=car,
            starts_at=starts_at,
            ends_at=starts_at + timedelta(days=1),
            billable_days=1,
            price_per_day=car.price_per_day,
            total_amount=car.price_per_day,
            currency=car.currency,
            pickup_location=car.pickup_address,
        )

    def test_payment_creation_and_pay_flow(self):
        payment = Payment.objects.create(
            order=self.order,
            amount=Decimal("25000.00"),
            currency=self.order.currency,
        )
        self.assertIsInstance(payment.pk, UUID)
        self.assertEqual(payment.payment_id, payment.pk)
        self.assertFalse(payment.is_paid)
        self.assertIsNone(payment.paid_at)

        self.assertTrue(payment.mark_as_paid())
        self.assertFalse(payment.mark_as_paid())
        payment.refresh_from_db()
        self.assertTrue(payment.is_paid)
        self.assertIsNotNone(payment.paid_at)

    def test_soft_delete(self):
        payment = Payment.objects.create(
            order=self.order,
            amount=Decimal("10000.00"),
            currency=self.order.currency,
        )
        payment.delete()
        payment.refresh_from_db()

        self.assertIsNotNone(payment.deleted_at)

    def test_payment_api_accepts_total_price_and_uses_uuid(self):
        create_url = reverse("payment-list")
        response = self.client.post(
            create_url,
            {"order": "invalid-uuid", "total_price": "25000.00"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("order", response.data)

        response = self.client.post(
            create_url,
            {"order": str(self.order.pk), "total_price": "25000.00"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["order"], str(self.order.pk))
        self.assertEqual(response.data["total_price"], response.data["amount"])
        self.assertEqual(response.data["currency"], self.order.currency)

        payment_id = UUID(response.data["payment_id"])
        self.assertEqual(Payment.objects.get(pk=payment_id).order_id, self.order.pk)
        pay_url = reverse("payment-pay", args=[payment_id])
        response = self.client.post(pay_url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["payment"]["is_paid"])

        response = self.client.post(pay_url)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["detail"], "Payment has already been completed.")
