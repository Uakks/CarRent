from celery import shared_task
from django.core.cache import cache

from apps.categories.models import Category, category_statistics_queryset


CATEGORY_STATS_TIMEOUT = 60 * 15  # 15 minutes


def category_statistics(category: Category) -> dict[str, str | int | None]:
    return {
        "category_id": str(category.pk),
        "slug": category.slug,
        "cars_count": category.active_cars_count,
        "avg_daily_price": (
            str(category.avg_daily_price) if category.avg_daily_price is not None else None
        ),
    }


@shared_task
def refresh_category_statistics(category_id: str) -> None:
    category = category_statistics_queryset(
        Category.objects.filter(pk=category_id, deleted_at__isnull=True)
    ).first()
    key = f"categories:stats:{category_id}"
    if category is None:
        cache.delete(key)
    else:
        cache.set(key, category_statistics(category), timeout=CATEGORY_STATS_TIMEOUT)


@shared_task(name="apps.categories.tasks.refresh_all_category_statistics")
def refresh_all_category_statistics() -> int:
    """Recalculate active car counts and average prices for all categories."""
    categories = category_statistics_queryset(
        Category.objects.filter(deleted_at__isnull=True)
    )

    updated = 0
    for category in categories.iterator():
        cache.set(
            f"categories:stats:{category.pk}",
            category_statistics(category),
            timeout=CATEGORY_STATS_TIMEOUT,
        )
        updated += 1

    return updated
