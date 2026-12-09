# Python modules
from datetime import (
    datetime,
    timedelta,
)
from typing import (
    Any,
    Optional,
)

# Django modules
from django.core.cache import cache
from django.db.models import (
    Exists,
    OuterRef,
    QuerySet,
)
from django.utils import timezone

# Third party modules
from redis import RedisError

# Project modules
from apps.cars.models import (
    AvailabilityBlock,
    Car,
    CarPhoto,
)
from apps.orders.services import blocking_orders


SUMMARY_PERIOD_DAYS = 30
SUMMARY_CACHE_TIMEOUT = 60 * 60
LIST_CACHE_TIMEOUT = 60 * 5
LIST_VERSION_KEY = "cars:list:version"


# ----------------------------------------------
# Availability
#
def overlapping_blocks(
    car_id: Any,
    starts_at: datetime,
    ends_at: datetime,
) -> QuerySet[AvailabilityBlock]:
    """
    Get availability blocks of the car which overlap the period.

    Parameters:
        car_id: UUID | OuterRef
            Car primary key (OuterRef is allowed for subqueries).
        starts_at: datetime
            Start of the period.
        ends_at: datetime
            End of the period.

    Returns:
        QuerySet[AvailabilityBlock]
            Overlapping blocks.
    """
    return AvailabilityBlock.objects.filter(
        car_id=car_id,
        deleted_at__isnull=True,
        starts_at__lt=ends_at,
        ends_at__gt=starts_at,
    )


def available_cars(
    queryset: QuerySet[Car],
    starts_at: datetime,
    ends_at: datetime,
) -> QuerySet[Car]:
    """
    Filter active cars which have no blocks and no blocking orders in the period.

    Parameters:
        queryset: QuerySet[Car]
            Cars to filter.
        starts_at: datetime
            Start of the period.
        ends_at: datetime
            End of the period.

    Returns:
        QuerySet[Car]
            Cars available for the whole period.
    """
    car_id: OuterRef = OuterRef("pk")
    return queryset.filter(
        ~Exists(overlapping_blocks(car_id, starts_at, ends_at)),
        ~Exists(blocking_orders(car_id, starts_at, ends_at)),
        status=Car.Status.ACTIVE,
        deleted_at__isnull=True,
    )


def currently_available_cars(
    queryset: QuerySet[Car],
    at: Optional[datetime] = None,
) -> QuerySet[Car]:
    """Filter cars which are available right now (or at the given moment)."""
    moment: datetime = at if at is not None else timezone.now()
    return available_cars(
        queryset=queryset,
        starts_at=moment,
        ends_at=moment + timedelta(microseconds=1),
    )


def has_open_orders(car: Car) -> bool:
    """True if the car has orders which are not finished yet."""
    return blocking_orders(car.pk, timezone.now()).exists()


# ----------------------------------------------
# Cache helpers (Redis may be unavailable locally)
#
def cache_get(key: str) -> Optional[Any]:
    """Get value from cache or None if the cache is unavailable."""
    try:
        return cache.get(key)
    except RedisError:
        return None


def cache_set(key: str, value: Any, timeout: Optional[int]) -> None:
    """Set value to cache, ignoring cache errors."""
    try:
        cache.set(key, value, timeout=timeout)
    except RedisError:
        pass


def get_list_cache_version() -> int:
    """Get current version of the cars list cache."""
    version: Optional[int] = cache_get(LIST_VERSION_KEY)
    return version or 1


def invalidate_list_cache() -> None:
    """Invalidate every cached cars list page by bumping the version."""
    cache_set(
        key=LIST_VERSION_KEY,
        value=get_list_cache_version() + 1,
        timeout=None,
    )


def build_list_cache_key(language: str, query_params: dict[str, Any]) -> str:
    """
    Build colon-separated cache key of a cars list page.

    Example: cars:list:v3:ru:city=...&page=2
    """
    query: str = "&".join(
        f"{name}={query_params[name]}" for name in sorted(query_params)
    )
    return f"cars:list:v{get_list_cache_version()}:{language}:{query}"


# ----------------------------------------------
# Car summary
#
def car_summary_key(car_id: Any) -> str:
    """Get cache key of the car summary."""
    return f"cars:summary:{car_id}"


def calculate_car_summary(car_id: Any) -> dict[str, Any]:
    """
    Calculate car statistics for the next SUMMARY_PERIOD_DAYS days.

    Returns:
        dict
            Photo, availability block and rental counts for the period.
    """
    now: datetime = timezone.now()
    horizon: datetime = now + timedelta(days=SUMMARY_PERIOD_DAYS)
    return {
        "photo_count": CarPhoto.objects.filter(
            car_id=car_id,
            deleted_at__isnull=True,
        ).count(),
        "availability_block_count": overlapping_blocks(car_id, now, horizon).count(),
        "rental_count": blocking_orders(car_id, now, horizon).count(),
        "period_starts_at": now.isoformat(),
        "period_ends_at": horizon.isoformat(),
    }


def get_car_summary(car_id: Any) -> dict[str, Any]:
    """Get car summary from cache or calculate it."""
    summary: Optional[dict[str, Any]] = cache_get(car_summary_key(car_id))
    if summary is None:
        summary = calculate_car_summary(car_id)
    return summary


def store_car_summary(car_id: Any) -> Optional[dict[str, Any]]:
    """Calculate and cache car summary. Returns None if the car doesn't exist."""
    if not Car.objects.filter(pk=car_id, deleted_at__isnull=True).exists():
        return None
    summary: dict[str, Any] = calculate_car_summary(car_id)
    cache_set(
        key=car_summary_key(car_id),
        value=summary,
        timeout=SUMMARY_CACHE_TIMEOUT,
    )
    return summary
