import random
from decimal import Decimal
from typing import Any

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.cars.models import Brand, City
from apps.categories.models import Category
from apps.matching.models import MatchingPreference

TRANSMISSIONS = ("automatic", "manual", None)
FUEL_TYPES = ("petrol", "diesel", "hybrid", "electric", None)
NAME_PREFIXES = ("Weekend", "City", "Business", "Family", "Economy", "Winter")


class Command(BaseCommand):
    help = "Generate test MatchingPreference records using bulk_create."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--count",
            type=int,
            default=20,
            help="Number of matching preferences to generate (default: 20).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        count = options["count"]
        verbosity = options["verbosity"]

        if count < 1:
            raise CommandError("--count must be a positive integer.")

        User = get_user_model()
        users = list(User.objects.filter(deleted_at__isnull=True, is_active=True))
        if not users:
            raise CommandError("No active users found. Create at least one user first.")

        cities = list(City.objects.filter(deleted_at__isnull=True)) or [None]
        categories = list(Category.objects.filter(deleted_at__isnull=True)) or [None]
        brands = list(Brand.objects.filter(deleted_at__isnull=True)) or [None]

        existing_keys = set(MatchingPreference.objects.values_list("user_id", "name"))

        to_create = []
        attempt = 0
        max_attempts = count * 5

        while len(to_create) < count and attempt < max_attempts:
            attempt += 1
            user = random.choice(users)
            name = f"{random.choice(NAME_PREFIXES)} Match #{attempt}"
            key = (user.pk, name)
            if key in existing_keys:
                continue
            existing_keys.add(key)

            min_price = Decimal(random.randrange(10000, 35000, 1000))
            max_price = min_price + Decimal(random.randrange(5000, 40000, 1000))

            to_create.append(
                MatchingPreference(
                    user=user,
                    city=random.choice(cities),
                    category=random.choice(categories),
                    brand=random.choice(brands),
                    name=name,
                    min_daily_price=min_price,
                    max_daily_price=max_price,
                    min_year=random.choice((2018, 2020, 2022, None)),
                    min_seats=random.choice((4, 5, 7, None)),
                    transmission=random.choice(TRANSMISSIONS),
                    fuel_type=random.choice(FUEL_TYPES),
                )
            )

        created = MatchingPreference.objects.bulk_create(to_create, batch_size=500)
        if verbosity >= 1:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Successfully created {len(created)} matching preferences."
                )
            )
