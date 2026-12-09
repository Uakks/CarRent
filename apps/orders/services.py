# Python modules
from datetime import datetime
from typing import (
    Any,
    Optional,
)

# Django modules
from django.db.models import (
    Q,
    QuerySet,
)
from django.utils import timezone

# Project modules
from apps.orders.models import RentalOrder


# Statuses which reserve the car for the order's period
BLOCKING_STATUSES = (
    RentalOrder.Status.PENDING,
    RentalOrder.Status.CONFIRMED,
    RentalOrder.Status.ACTIVE,
)


def blocking_orders(
    car_id: Any,
    starts_at: datetime,
    ends_at: Optional[datetime] = None,
) -> QuerySet[RentalOrder]:
    """
    Get rental orders which block the car in the given period.

    A pending order blocks the car only while its hold has not expired.

    Parameters:
        car_id: UUID | OuterRef
            Car primary key (OuterRef is allowed for subqueries).
        starts_at: datetime
            Start of the period.
        ends_at: Optional[datetime]
            End of the period. If None, every order which is not finished
            by starts_at is returned (open orders).

    Returns:
        QuerySet[RentalOrder]
            Orders overlapping the period.
    """
    now: datetime = timezone.now()
    period_filter: Q = Q(ends_at__gt=starts_at)
    if ends_at is not None:
        period_filter &= Q(starts_at__lt=ends_at)

    active_hold_filter: Q = ~Q(status=RentalOrder.Status.PENDING) | Q(
        hold_expires_at__isnull=True
    ) | Q(hold_expires_at__gt=now)

    return RentalOrder.objects.filter(
        period_filter,
        active_hold_filter,
        car_id=car_id,
        status__in=BLOCKING_STATUSES,
        deleted_at__isnull=True,
    )
