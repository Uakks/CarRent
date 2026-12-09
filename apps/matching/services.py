from django.conf import settings
from django.db.models import Exists, OuterRef, QuerySet
from django.utils import translation

from apps.cars.models import AvailabilityBlock, Car
from apps.orders.models import RentalOrder

from .models import MatchingPreference

ACTIVE_BOOKING_STATUSES = (
    RentalOrder.Status.PENDING,
    RentalOrder.Status.CONFIRMED,
    RentalOrder.Status.ACTIVE,
)


def get_localized_field(obj, field_prefix: str, language: str | None = None) -> str | None:
    """Return localized model field (e.g. name_en / name_ru / name_kk) with fallback to English."""
    if obj is None:
        return None
    allowed = {code for code, _ in settings.LANGUAGES}
    raw = (language or translation.get_language() or settings.LANGUAGE_CODE).lower()
    lang = raw.replace("_", "-").split("-", 1)[0]
    if lang not in allowed:
        lang = settings.LANGUAGE_CODE

    for code in dict.fromkeys((lang, settings.LANGUAGE_CODE, "en")):
        value = getattr(obj, f"{field_prefix}_{code}", None)
        if value:
            return value
    return None


def filter_cars_by_criteria(
    *,
    city_id=None,
    category_id=None,
    brand_id=None,
    min_daily_price=None,
    max_daily_price=None,
    min_year=None,
    min_seats=None,
    transmission: str | None = None,
    fuel_type: str | None = None,
    starts_at=None,
    ends_at=None,
) -> QuerySet[Car]:
    """Return active, available cars matching the given filter criteria."""
    queryset = (
        Car.objects.select_related("city", "category", "model", "model__brand", "owner")
        .filter(
            deleted_at__isnull=True,
            status="active",
            city__deleted_at__isnull=True,
            category__deleted_at__isnull=True,
            model__deleted_at__isnull=True,
            model__brand__deleted_at__isnull=True,
        )
    )

    if city_id is not None:
        queryset = queryset.filter(city_id=city_id)
    if category_id is not None:
        queryset = queryset.filter(category_id=category_id)
    if brand_id is not None:
        queryset = queryset.filter(model__brand_id=brand_id)
    if min_daily_price is not None:
        queryset = queryset.filter(price_per_day__gte=min_daily_price)
    if max_daily_price is not None:
        queryset = queryset.filter(price_per_day__lte=max_daily_price)
    if min_year is not None:
        queryset = queryset.filter(year__gte=min_year)
    if min_seats is not None:
        queryset = queryset.filter(seats__gte=min_seats)
    if transmission:
        queryset = queryset.filter(transmission__iexact=transmission.strip())
    if fuel_type:
        queryset = queryset.filter(fuel_type__iexact=fuel_type.strip())

    if starts_at is not None and ends_at is not None:
        overlapping_blocks = AvailabilityBlock.objects.filter(
            car_id=OuterRef("pk"),
            deleted_at__isnull=True,
            starts_at__lt=ends_at,
            ends_at__gt=starts_at,
        )
        overlapping_orders = RentalOrder.objects.filter(
            car_id=OuterRef("pk"),
            deleted_at__isnull=True,
            status__in=ACTIVE_BOOKING_STATUSES,
            starts_at__lt=ends_at,
            ends_at__gt=starts_at,
        )
        queryset = queryset.annotate(
            has_block_conflict=Exists(overlapping_blocks),
            has_order_conflict=Exists(overlapping_orders),
        ).filter(has_block_conflict=False, has_order_conflict=False)

    return queryset.order_by("price_per_day", "-year", "car_id")


def get_matching_cars_for_preference(
    preference: MatchingPreference,
    *,
    starts_at=None,
    ends_at=None,
) -> QuerySet[Car]:
    """Return matching cars for a saved MatchingPreference instance."""
    return filter_cars_by_criteria(
        city_id=preference.city_id,
        category_id=preference.category_id,
        brand_id=preference.brand_id,
        min_daily_price=preference.min_daily_price,
        max_daily_price=preference.max_daily_price,
        min_year=preference.min_year,
        min_seats=preference.min_seats,
        transmission=preference.transmission,
        fuel_type=preference.fuel_type,
        starts_at=starts_at,
        ends_at=ends_at,
    )
