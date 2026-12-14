# Python modules
from datetime import datetime
from decimal import Decimal
from random import (
    choice,
    choices,
    randint,
)
from string import (
    ascii_uppercase,
    digits,
)
from typing import Any

# Django modules
from django.core.management.base import (
    BaseCommand,
    CommandError,
    CommandParser,
)
from django.db import transaction

# Project modules
from apps.cars.models import (
    Brand,
    Car,
    CarModel,
    City,
)
from apps.categories.models import Category
from apps.users.models import CustomUser


class Command(BaseCommand):
    """
    Generate catalogue references (brands, models, cities, categories) and cars.

    Usage: python manage.py generatecars --cars 100
    """

    help = (
        "Generate brands, car models, cities, categories and cars for existing users."
    )

    DEFAULT_CARS_CNT = 50
    BATCH_SIZE = 500
    VIN_ALPHABET = "".join(c for c in ascii_uppercase + digits if c not in "IOQ")

    BRANDS_AND_MODELS = {
        "Toyota": ("Camry", "Corolla", "RAV4", "Land Cruiser"),
        "Hyundai": ("Accent", "Elantra", "Tucson", "Santa Fe"),
        "Kia": ("Rio", "K5", "Sportage"),
        "Chevrolet": ("Cobalt", "Tracker", "Malibu"),
        "Lexus": ("ES", "RX"),
    }
    CITIES = (
        ("almaty", "Almaty", "Алматы", "Алматы"),
        ("astana", "Astana", "Астана", "Астана"),
        ("shymkent", "Shymkent", "Шымкент", "Шымкент"),
        ("karaganda", "Karaganda", "Караганда", "Қарағанды"),
    )
    CATEGORIES = (
        ("economy", "Economy", "Эконом", "Үнемді"),
        ("comfort", "Comfort", "Комфорт", "Жайлы"),
        ("suv", "SUV", "Внедорожник", "Жолтабмас"),
    )
    COLORS = ("white", "black", "silver", "grey", "blue", "red")

    def add_arguments(self, parser: CommandParser) -> None:
        """Command line arguments."""
        parser.add_argument(
            "--cars",
            type=int,
            default=self.DEFAULT_CARS_CNT,
            help="Number of cars to create.",
        )
        parser.add_argument(
            "--owner-email",
            type=str,
            default=None,
            help="Email of the owner of all cars (random active users by default).",
        )

    def __get_owner_ids(self, owner_email: str | None) -> list[Any]:
        """Get IDs of users who will own the cars."""
        users = CustomUser.objects.filter(is_active=True, deleted_at__isnull=True)
        if owner_email:
            users = users.filter(email__iexact=owner_email)
        owner_ids: list[Any] = list(users.values_list("pk", flat=True))
        if not owner_ids:
            raise CommandError(
                "Users not found. Create a user first (createsuperuser)."
            )
        return owner_ids

    def __create_references(self) -> tuple[list[CarModel], list[City], list[Category]]:
        """Create missing brands, models, cities and categories. Returns them."""
        existing_brands: dict[str, Brand] = {
            brand.name: brand for brand in Brand.objects.filter(deleted_at__isnull=True)
        }
        Brand.objects.bulk_create(
            [
                Brand(name=name)
                for name in self.BRANDS_AND_MODELS
                if name not in existing_brands
            ]
        )
        brands: dict[str, Brand] = {
            brand.name: brand for brand in Brand.objects.filter(deleted_at__isnull=True)
        }

        existing_models: set[tuple[Any, str]] = set(
            CarModel.objects.filter(deleted_at__isnull=True).values_list(
                "brand_id", "name"
            )
        )
        CarModel.objects.bulk_create(
            [
                CarModel(brand=brands[brand_name], name=model_name)
                for brand_name, model_names in self.BRANDS_AND_MODELS.items()
                for model_name in model_names
                if (brands[brand_name].pk, model_name) not in existing_models
            ]
        )

        existing_cities: set[str] = set(City.objects.values_list("slug", flat=True))
        City.objects.bulk_create(
            [
                City(slug=slug, name_en=name_en, name_ru=name_ru, name_kk=name_kk)
                for slug, name_en, name_ru, name_kk in self.CITIES
                if slug not in existing_cities
            ]
        )

        existing_categories: set[str] = set(
            Category.objects.values_list("slug", flat=True)
        )
        Category.objects.bulk_create(
            [
                Category(slug=slug, name_en=name_en, name_ru=name_ru, name_kk=name_kk)
                for slug, name_en, name_ru, name_kk in self.CATEGORIES
                if slug not in existing_categories
            ]
        )

        return (
            list(CarModel.objects.filter(deleted_at__isnull=True)),
            list(City.objects.filter(deleted_at__isnull=True)),
            list(Category.objects.filter(deleted_at__isnull=True)),
        )

    def __generate_vin(self, used_vins: set[str]) -> str:
        """Generate a unique 17 character VIN."""
        while True:
            vin: str = "".join(choices(self.VIN_ALPHABET, k=Car.VIN_MAX_LEN))
            if vin not in used_vins:
                used_vins.add(vin)
                return vin

    def __create_cars(self, cars_cnt: int, owner_ids: list[Any]) -> int:
        """Create cars with bulk_create, without queries inside the loop."""
        car_models, cities, categories = self.__create_references()
        used_vins: set[str] = set(
            Car.objects.exclude(vin__isnull=True).values_list("vin", flat=True)
        )

        cars_to_create: list[Car] = []
        i: int
        for i in range(cars_cnt):
            city: City = choice(cities)
            cars_to_create.append(
                Car(
                    owner_id=choice(owner_ids),
                    category=choice(categories),
                    model=choice(car_models),
                    city=city,
                    vin=self.__generate_vin(used_vins),
                    year=randint(2012, 2025),
                    color=choice(self.COLORS),
                    transmission=choice(
                        (Car.Transmission.AUTOMATIC, Car.Transmission.MANUAL)
                    ),
                    fuel_type=choice(
                        (Car.FuelType.PETROL, Car.FuelType.HYBRID, Car.FuelType.DIESEL)
                    ),
                    seats=choice((4, 5, 5, 7)),
                    mileage_km=randint(5_000, 200_000),
                    price_per_day=Decimal(randint(8, 60) * 1000),
                    currency="KZT",
                    pickup_address=f"{city.name_en}, street {randint(1, 200)}",
                    description_en="Clean car, ready for rent.",
                    description_ru="Чистая машина, готова к аренде.",
                    description_kk="Таза көлік, жалға беруге дайын.",
                )
            )

        Car.objects.bulk_create(cars_to_create, batch_size=self.BATCH_SIZE)
        return len(cars_to_create)

    def handle(self, *args: tuple[Any, ...], **kwargs: dict[str, Any]) -> None:
        """Command entry point."""
        cars_cnt: int = kwargs["cars"]
        if cars_cnt < 1:
            raise CommandError("--cars must be a positive number.")

        start_time: datetime = datetime.now()
        with transaction.atomic():
            created_cnt: int = self.__create_cars(
                cars_cnt=cars_cnt,
                owner_ids=self.__get_owner_ids(kwargs["owner_email"]),
            )

        if kwargs["verbosity"] >= 1:
            self.stdout.write(
                self.style.SUCCESS(
                    "Created {} cars in {} seconds.".format(
                        created_cnt,
                        (datetime.now() - start_time).total_seconds(),
                    )
                )
            )
