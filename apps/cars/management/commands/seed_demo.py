from base64 import b64decode
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from django.contrib.auth.hashers import make_password
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.abstracts.models import Language
from apps.cars.models import (
    AvailabilityBlock, Brand, Car, CarModel, CarPhoto, City,
)
from apps.cars.services import invalidate_list_cache
from apps.categories.models import Category
from apps.favourites.models import Favourite
from apps.matching.models import MatchingPreference
from apps.orders.models import RentalOrder
from apps.payments.models import Payment, Refund
from apps.reviews.models import Review
from apps.users.models import CustomUser

OWNER_EMAIL = "demo-owner@carrent.example"
RENTER_EMAIL = "demo-renter@carrent.example"
PHOTO_PATH = "cars/photos/carrent-demo.png"
# A small placeholder illustration that ships with the demo data.
PHOTO_PNG = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAIAAAABACAIAAABdtOgoAAABaklEQVR42u3bsREBURSF4d"
    "sLJehAG6oQC1SgAx1oQwFCI5STbSAi3DHY5+565+z4Z07Mue9b68164trciDDBEgAAAAEA"
    "AAIAAAQAAAgAABAAACAAAEAAAIAAAAABAAACAACDZbJYC/PvANrVdzMI7ervTpd0Ei9iaB"
    "Daa18IYGIQ2juPFsDBILT3fTmA3CC037oOAFqD0O55TACEBqHdcfoAqAxivHt5twAAQEGm"
    "s7n5OpY3bA7LdnwBHiO9i8+iJxqOA+DDbCYG6YYjAOicTW4wYEM7gMLZhAbDNvQC+Go2ic"
    "HgDd0BVpttO4YAPRtaAzzN9nJCLUD/hgAAUPzplt+FftHQ62FcYrzKT8FMGgLwHwAlewwt"
    "gKphN8D+eE4kscvOvVE61RpqAL6dsPLq12woAyifULL61RqKfxPunE1+METbMLQTmhxPEz"
    "aM+qOaH1eu3JDj6fw/AAACAAAEAAAIAAAQAAAgFXMH9y59+nEAIogAAAAASUVORK5CYII="
)


def demo_id(name: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"https://carrent.example/demo/{name}")


def ensure_demo_photo() -> None:
    if not default_storage.exists(PHOTO_PATH):
        default_storage.save(PHOTO_PATH, ContentFile(PHOTO_PNG))


class Command(BaseCommand):
    help = "Seed an example rental and records for every domain model."

    def handle(self, *args: Any, **options: Any) -> None:
        with transaction.atomic():
            self.seed_records()

        if options["verbosity"]:
            self.stdout.write(self.style.SUCCESS("Demo data is ready."))
            self.stdout.write(
                f"Demo accounts: {OWNER_EMAIL} and {RENTER_EMAIL}. "
                "Set their passwords with changepassword to sign in."
            )

    def seed_records(self) -> None:
        owner, _ = CustomUser.objects.get_or_create(
            email=OWNER_EMAIL,
            defaults={"first_name": "Owner", "password": make_password(None)},
        )
        renter, _ = CustomUser.objects.get_or_create(
            email=RENTER_EMAIL,
            defaults={"first_name": "Renter", "password": make_password(None)},
        )
        brand, _ = Brand.objects.get_or_create(
            name="Toyota", deleted_at__isnull=True,
        )
        car_model, _ = CarModel.objects.get_or_create(
            brand=brand, name="Corolla", deleted_at__isnull=True,
        )
        city, _ = City.objects.get_or_create(
            slug="demo-konaev",
            defaults={
                "name_en": "Konaev", "name_ru": "Конаев", "name_kk": "Қонаев",
            },
        )
        category, _ = Category.objects.get_or_create(
            slug="demo-economy",
            defaults={
                "name_en": "Economy", "name_ru": "Эконом", "name_kk": "Үнемді",
            },
        )
        car, created = Car.objects.get_or_create(
            pk=demo_id("car"),
            defaults={
                "owner": owner,
                "category": category,
                "model": car_model,
                "city": city,
                "year": 2022,
                "color": "blue",
                "transmission": Car.Transmission.AUTOMATIC,
                "fuel_type": Car.FuelType.HYBRID,
                "seats": 5,
                "mileage_km": 35_000,
                "price_per_day": Decimal("14000.00"),
                "currency": "KZT",
                "pickup_address": "Konaev city centre",
            },
        )
        photo, _ = CarPhoto.objects.get_or_create(
            car=car, position=1, deleted_at__isnull=True,
            defaults={"image": PHOTO_PATH},
        )
        if photo.image.name == PHOTO_PATH:
            transaction.on_commit(ensure_demo_photo)
        if created:
            transaction.on_commit(invalidate_list_cache)

        now = timezone.now()
        AvailabilityBlock.objects.get_or_create(
            pk=demo_id("maintenance"),
            defaults={
                "car": car,
                "starts_at": now + timedelta(days=2),
                "ends_at": now + timedelta(days=3),
                "reason": "Scheduled maintenance",
            },
        )
        order, _ = RentalOrder.objects.get_or_create(
            pk=demo_id("order"),
            defaults={
                "car": car,
                "renter": renter,
                "starts_at": now - timedelta(days=7),
                "ends_at": now - timedelta(days=5),
                "billable_days": 2,
                "price_per_day": car.price_per_day,
                "total_amount": 2 * car.price_per_day,
                "currency": car.currency,
                "pickup_location": car.pickup_address,
                "status": RentalOrder.Status.COMPLETED,
            },
        )
        payment, _ = Payment.objects.get_or_create(
            idempotency_key=demo_id("payment"),
            defaults={
                "order": order,
                "amount": order.total_amount,
                "currency": order.currency,
                "status": Payment.Status.PAID,
                "start_datetime": order.starts_at,
                "paid_at": order.starts_at - timedelta(days=1),
            },
        )
        Refund.objects.get_or_create(
            idempotency_key=demo_id("refund"),
            defaults={
                "payment": payment,
                "amount": Decimal("1000.00"),
                "reason": "Service adjustment",
                "status": Refund.Status.SUCCEEDED,
            },
        )
        Review.objects.get_or_create(
            order=order,
            defaults={
                "rating": 5,
                "original_language": Language.ENGLISH,
                "comment_en": "Clean car and easy pickup.",
                "comment_ru": "Чистая машина, удобно забирать.",
                "comment_kk": "Көлік таза, алып кету ыңғайлы.",
            },
        )
        Favourite.objects.get_or_create(
            user=renter, car=car, deleted_at__isnull=True,
        )
        MatchingPreference.objects.get_or_create(
            user=renter, name="Demo: Konaev economy cars",
            defaults={"city": city, "category": category, "brand": brand},
        )
