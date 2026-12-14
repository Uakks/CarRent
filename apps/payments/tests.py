from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from apps.cars.models import Brand, Car, CarModel, City
from apps.categories.models import Category
from apps.orders.models import RentalOrder
from apps.payments.models import Payment, Refund
from apps.payments.tasks import process_pending_refunds


User = get_user_model()


def jwt_headers(user) -> dict[str, str]:
    token = str(RefreshToken.for_user(user).access_token)
    return {"HTTP_AUTHORIZATION": f"JWT {token}"}


class PaymentAndRefundAPITest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.renter = User.objects.create_user(
            email="renter@example.test", password="Password123!"
        )
        cls.other_user = User.objects.create_user(
            email="other@example.test", password="Password123!"
        )
        brand = Brand.objects.create(name="Toyota")
        car = Car.objects.create(
            owner=cls.other_user,
            category=Category.objects.create(
                slug="sedan", name_en="Sedan", name_ru="Седан", name_kk="Седан"
            ),
            model=CarModel.objects.create(brand=brand, name="Camry"),
            city=City.objects.create(
                slug="almaty", name_en="Almaty", name_ru="Алматы", name_kk="Алматы"
            ),
            year=2022,
            color="white",
            transmission="automatic",
            fuel_type="petrol",
            seats=5,
            mileage_km=5000,
            price_per_day=Decimal("25000.00"),
            currency="KZT",
            pickup_address="Airport",
        )
        starts_at = timezone.now()
        cls.order = RentalOrder.objects.create(
            renter=cls.renter,
            car=car,
            starts_at=starts_at,
            ends_at=starts_at + timedelta(days=2),
            billable_days=2,
            price_per_day=car.price_per_day,
            total_amount=Decimal("50000.00"),
            currency=car.currency,
            pickup_location=car.pickup_address,
        )

    def test_owner_can_create_pay_and_refund(self):
        headers = jwt_headers(self.renter)

        create_resp = self.client.post(
            reverse("payment-list"),
            {"order": str(self.order.pk), "amount": "50000.00"},
            content_type="application/json",
            **headers,
        )
        self.assertEqual(create_resp.status_code, 201, create_resp.data)
        payment_id = create_resp.data["id"]

        pay_resp = self.client.post(
            reverse("payment-pay", args=[payment_id]), **headers
        )
        self.assertEqual(pay_resp.status_code, 200, pay_resp.data)
        self.assertTrue(pay_resp.data["payment"]["is_paid"])
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, RentalOrder.Status.CONFIRMED)

        second_pay = self.client.post(
            reverse("payment-pay", args=[payment_id]), **headers
        )
        self.assertEqual(second_pay.status_code, 400)

        refund_resp = self.client.post(
            reverse("refund-list"),
            {"payment": payment_id, "amount": "20000.00", "reason": "early_return"},
            content_type="application/json",
            **headers,
        )
        self.assertEqual(refund_resp.status_code, 201, refund_resp.data)

        over_refund = self.client.post(
            reverse("refund-list"),
            {"payment": payment_id, "amount": "40000.00", "reason": "duplicate"},
            content_type="application/json",
            **headers,
        )
        self.assertEqual(over_refund.status_code, 400)

        processed = process_pending_refunds()
        self.assertEqual(processed, 1)
        self.assertEqual(
            Refund.objects.get(pk=refund_resp.data["id"]).status,
            Refund.Status.SUCCEEDED,
        )

    def test_owner_can_cancel_pending_refund(self):
        headers = jwt_headers(self.renter)
        payment = Payment.objects.create(
            order=self.order,
            amount=Decimal("50000.00"),
            currency="KZT",
            status=Payment.Status.PAID,
        )
        refund = Refund.objects.create(
            payment=payment,
            amount=Decimal("10000.00"),
            reason="changed_mind",
        )
        cancel_resp = self.client.post(
            reverse("refund-cancel", args=[refund.pk]), **headers
        )
        self.assertEqual(cancel_resp.status_code, 200)
        refund.refresh_from_db()
        self.assertEqual(refund.status, Refund.Status.CANCELLED)

    def test_checkout_rejects_cancelled_and_elapsed_orders(self):
        payment = Payment.objects.create(
            order=self.order,
            amount=self.order.total_amount,
            currency=self.order.currency,
        )
        url = reverse("payment-pay", args=[payment.pk])
        headers = jwt_headers(self.renter)
        for state, expiry in (
            (RentalOrder.Status.CANCELLED, None),
            (RentalOrder.Status.PENDING, timezone.now() - timedelta(minutes=1)),
            (RentalOrder.Status.CONFIRMED, None),
        ):
            with self.subTest(state=state):
                RentalOrder.objects.filter(pk=self.order.pk).update(
                    status=state, hold_expires_at=expiry
                )
                self.assertEqual(self.client.post(url, **headers).status_code, 400)
                payment.refresh_from_db()
                self.order.refresh_from_db()
                self.assertEqual(payment.status, Payment.Status.PENDING)
                self.assertEqual(self.order.status, state)

    def test_checkout_rolls_back_confirmation_when_payment_terms_mismatch(self):
        payment = Payment.objects.create(
            order=self.order, amount=1, currency=self.order.currency
        )
        response = self.client.post(
            reverse("payment-pay", args=[payment.pk]), **jwt_headers(self.renter)
        )
        self.assertEqual(response.status_code, 400)
        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(self.order.status, RentalOrder.Status.PENDING)

    def test_payment_creation_requires_matching_amount_and_currency(self):
        for payload in ({"amount": "1.00"}, {"currency": "USD"}):
            with self.subTest(payload=payload):
                response = self.client.post(
                    reverse("payment-list"),
                    {
                        "order": str(self.order.pk),
                        "amount": str(self.order.total_amount),
                        **payload,
                    },
                    content_type="application/json",
                    **jwt_headers(self.renter),
                )
                self.assertEqual(response.status_code, 400)
        self.assertFalse(self.order.payments.exists())

    def test_stranger_cannot_pay_or_delete_someone_elses_payment(self):
        payment = Payment.objects.create(
            order=self.order, amount=Decimal("50000.00"), currency="KZT"
        )
        headers = jwt_headers(self.other_user)

        pay_resp = self.client.post(
            reverse("payment-pay", args=[payment.pk]), **headers
        )
        self.assertEqual(pay_resp.status_code, 403)

        del_resp = self.client.delete(
            reverse("payment-detail", args=[payment.pk]), **headers
        )
        self.assertEqual(del_resp.status_code, 403)

    def test_unauthenticated_access_is_rejected(self):
        response = self.client.get(reverse("payment-list"))
        self.assertEqual(response.status_code, 401)
