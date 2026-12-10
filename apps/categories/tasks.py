from celery import shared_task
from django.core.cache import cache
from django.db.models import Avg, Count, Q

from apps.categories.models import Category


CATEGORY_STATS_TIMEOUT = 60 * 15  # 15 minutes


@shared_task(name="apps.categories.tasks.refresh_all_category_statistics")
def refresh_all_category_statistics() -> int:
    """Recalculate active car counts and average prices for all categories."""
    categories = Category.objects.filter(deleted_at__isnull=True).annotate(
        active_cars_count=Count("cars", filter=Q(cars__deleted_at__isnull=True)),
        avg_daily_price=Avg(
            "cars__price_per_day", filter=Q(cars__deleted_at__isnull=True)
        ),
    )

    updated = 0
    for category in categories:
        cache.set(
            f"categories:stats:{category.pk}",
            {
                "category_id": str(category.pk),
                "slug": category.slug,
                "cars_count": category.active_cars_count,
                "avg_daily_price": (
                    str(category.avg_daily_price)
                    if category.avg_daily_price is not None
                    else None
                ),
            },
            timeout=CATEGORY_STATS_TIMEOUT,
        )
        updated += 1

    return updated
