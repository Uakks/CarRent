# Python modules
from datetime import datetime
from random import (
    randint,
    sample,
)
from typing import Any

# Django modules
from django.core.management.base import (
    BaseCommand,
    CommandError,
    CommandParser,
)

# Project modules
from apps.cars.models import Car
from apps.favourites.models import Favourite
from apps.users.models import CustomUser


class Command(BaseCommand):
    """
    Generate random favourites for existing users and active cars.

    Usage: python manage.py generatefavourites --max-per-user 5
    """

    help = "Generate random favourites for existing users and active cars."

    DEFAULT_MAX_PER_USER = 5
    BATCH_SIZE = 500

    def add_arguments(self, parser: CommandParser) -> None:
        """Command line arguments."""
        parser.add_argument(
            "--max-per-user",
            type=int,
            default=self.DEFAULT_MAX_PER_USER,
            help="Maximum number of favourites created for one user.",
        )
        parser.add_argument(
            "--users",
            type=int,
            default=None,
            help="Limit the number of users (all active users by default).",
        )

    def __create_favourites(self, max_per_user: int, users_limit: int | None) -> int:
        """
        Create favourites without queries inside the loop.

        Parameters:
            max_per_user: int
                Maximum favourites for one user.
            users_limit: int | None
                Maximum number of users.

        Returns:
            int
                Number of created favourites.
        """
        user_ids: list[Any] = list(
            CustomUser.objects.filter(
                is_active=True,
                deleted_at__isnull=True,
            ).values_list("pk", flat=True)[:users_limit]
        )
        car_ids: list[Any] = list(
            Car.objects.filter(
                status=Car.Status.ACTIVE,
                deleted_at__isnull=True,
            ).values_list("pk", flat=True)
        )
        if not user_ids or not car_ids:
            raise CommandError("Create active users and cars first.")

        # Preload existing pairs to avoid a query per favourite
        existing_pairs: set[tuple[Any, Any]] = set(
            Favourite.objects.filter(
                deleted_at__isnull=True,
            ).values_list("user_id", "car_id")
        )

        favourites_to_create: list[Favourite] = []
        user_id: Any
        for user_id in user_ids:
            favourites_cnt: int = randint(0, min(max_per_user, len(car_ids)))
            car_id: Any
            for car_id in sample(car_ids, favourites_cnt):
                if (user_id, car_id) in existing_pairs:
                    continue
                existing_pairs.add((user_id, car_id))
                favourites_to_create.append(
                    Favourite(
                        user_id=user_id,
                        car_id=car_id,
                    )
                )

        Favourite.objects.bulk_create(
            favourites_to_create,
            batch_size=self.BATCH_SIZE,
        )
        return len(favourites_to_create)

    def handle(self, *args: tuple[Any, ...], **kwargs: dict[str, Any]) -> None:
        """Command entry point."""
        max_per_user: int = kwargs["max_per_user"]
        if max_per_user < 1:
            raise CommandError("--max-per-user must be a positive number.")

        start_time: datetime = datetime.now()
        created_cnt: int = self.__create_favourites(
            max_per_user=max_per_user,
            users_limit=kwargs["users"],
        )

        if kwargs["verbosity"] >= 1:
            self.stdout.write(
                self.style.SUCCESS(
                    "Created {} favourites in {} seconds.".format(
                        created_cnt,
                        (datetime.now() - start_time).total_seconds(),
                    )
                )
            )
