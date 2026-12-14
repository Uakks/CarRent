from datetime import datetime
from decimal import Decimal
from uuid import UUID

from django.conf import settings
from django.db.models import QuerySet
from django.utils import translation

from apps.cars.models import Car, City
from apps.cars.services import available_cars
from apps.categories.models import Category

from .models import MatchingPreference


def get_localized_field(
    obj: Car | Category | City | None,
    field_prefix: str,
    language: str | None = None,
) -> str | None:
    """Return a localized field, falling back to English if needed."""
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
    city_id: UUID | str | None = None,
    category_id: UUID | str | None = None,
    brand_id: UUID | str | None = None,
    min_daily_price: Decimal | None = None,
    max_daily_price: Decimal | None = None,
    min_year: int | None = None,
    min_seats: int | None = None,
    transmission: str | None = None,
    fuel_type: str | None = None,
    starts_at: datetime | None = None,
    ends_at: datetime | None = None,
) -> QuerySet[Car]:
    """Return active, available cars matching the given filter criteria."""
    queryset = Car.objects.select_related("city", "category", "model__brand").filter(
        deleted_at__isnull=True,
        status="active",
        city__deleted_at__isnull=True,
        category__deleted_at__isnull=True,
        model__deleted_at__isnull=True,
        model__brand__deleted_at__isnull=True,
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
        queryset = available_cars(queryset, starts_at, ends_at)

    return queryset.order_by("price_per_day", "-year", "car_id")


def get_matching_cars_for_preference(
    preference: MatchingPreference,
    *,
    starts_at: datetime | None = None,
    ends_at: datetime | None = None,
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
