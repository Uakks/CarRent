# Python modules
from typing import (
    Any,
    Optional,
)

# Third party modules
from celery import shared_task

# Project modules
from apps.cars.models import Car
from apps.cars.services import store_car_summary


@shared_task(
    name="apps.cars.tasks.refresh_car_summary",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def refresh_car_summary(car_id: str) -> Optional[dict[str, Any]]:
    """
    Recalculate and cache summary of one car.

    Parameters:
        car_id: str
            Car primary key (tasks receive IDs only, never model instances).

    Returns:
        Optional[dict]
            The stored summary or None if the car doesn't exist.
    """
    return store_car_summary(car_id)


@shared_task(name="apps.cars.tasks.refresh_car_summaries")
def refresh_car_summaries() -> int:
    """
    Periodic task (Celery Beat): queue summary refresh for every car.

    Returns:
        int
            Number of queued cars.
    """
    queued_cnt: int = 0
    car_id: Any
    for car_id in (
        Car.objects.filter(deleted_at__isnull=True)
        .values_list("pk", flat=True)
        .iterator()
    ):
        refresh_car_summary.delay(str(car_id))
        queued_cnt += 1
    return queued_cnt
