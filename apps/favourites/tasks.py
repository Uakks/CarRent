# Python modules
from datetime import datetime

# Third party modules
from celery import shared_task

# Django modules
from django.db.models import (
    Exists,
    OuterRef,
    QuerySet,
)
from django.utils import timezone

# Project modules
from apps.cars.models import Car
from apps.cars.services import currently_available_cars
from apps.favourites.models import Favourite


def update_availability_snapshots(queryset: QuerySet[Favourite]) -> int:
    """
    Save current availability of the favourite cars with one UPDATE query.

    Parameters:
        queryset: QuerySet[Favourite]
            Favourites to update.

    Returns:
        int
            Number of updated favourites.
    """
    checked_at: datetime = timezone.now()
    available: QuerySet[Car] = currently_available_cars(
        queryset=Car.objects.all(),
        at=checked_at,
    )
    return queryset.filter(
        deleted_at__isnull=True,
    ).update(
        availability_snapshot=Exists(available.filter(pk=OuterRef("car_id"))),
        availability_checked_at=checked_at,
    )


@shared_task(
    name="apps.favourites.tasks.update_favourite_availability",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def update_favourite_availability(favourite_id: str) -> int:
    """
    Refresh availability snapshot of one favourite.

    Parameters:
        favourite_id: str
            Favourite primary key (tasks receive IDs only).

    Returns:
        int
            1 if the favourite was updated, otherwise 0.
    """
    return update_availability_snapshots(
        Favourite.objects.filter(pk=favourite_id)
    )


@shared_task(name="apps.favourites.tasks.refresh_favourite_availability")
def refresh_favourite_availability() -> int:
    """
    Periodic task (Celery Beat, every 5 minutes): refresh availability
    snapshots of all favourites.

    Returns:
        int
            Number of updated favourites.
    """
    return update_availability_snapshots(Favourite.objects.all())
