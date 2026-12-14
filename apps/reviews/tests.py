from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.orders.models import RentalOrder
from apps.orders.tests import create_car, create_order

from .models import Review


class ReviewApiTest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.renter = User.objects.create_user(
            email="renter@example.test", first_name="Aida"
        )
        cls.stranger = User.objects.create_user(email="stranger@example.test")
        cls.car = create_car(User.objects.create_user(email="owner@example.test"))
        cls.order = create_order(
            cls.renter,
            cls.car,
            timezone.now() - timedelta(days=5),
            RentalOrder.Status.COMPLETED,
        )

    def setUp(self):
        cache.clear()

    def post_review(self):
        return self.client.post(
            reverse("review-list"),
            {
                "order": str(self.order.pk),
                "rating": 5,
                "comment": "Отлично",
                "language": "ru",
            },
            format="json",
        )

    def test_create_once(self):
        self.client.force_authenticate(self.renter)
        response = self.post_review()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["text"], "Отлично")
        self.assertEqual(self.post_review().status_code, 400)

    def test_stranger_cannot_review_or_edit(self):
        self.client.force_authenticate(self.stranger)
        self.assertEqual(self.post_review().status_code, 400)
        review = Review.objects.create(
            order=self.order, rating=4, original_language="en", comment_en="Nice"
        )
        url = reverse("review-detail", args=[review.pk])
        self.assertEqual(
            self.client.patch(url, {"rating": 1}, format="json").status_code, 403
        )

    def test_public_list_and_soft_delete(self):
        review = Review.objects.create(
            order=self.order, rating=4, original_language="en", comment_en="Nice"
        )
        self.assertEqual(
            len(
                self.client.get(reverse("review-list"), {"car": str(self.car.pk)}).data[
                    "results"
                ]
            ),
            1,
        )

        self.client.force_authenticate(self.renter)
        self.assertEqual(
            self.client.delete(reverse("review-detail", args=[review.pk])).status_code,
            204,
        )
        review.refresh_from_db()
        self.assertIsNotNone(review.deleted_at)
