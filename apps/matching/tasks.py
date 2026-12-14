from celery import Task, shared_task
from django.utils import timezone, translation

from .caches import (
    SUMMARY_TTL,
    invalidate_preference_matches_cache,
    preference_summary_key,
    publish_matching_event,
    safe_cache_set,
)
from .models import MatchingPreference
from .services import get_matching_cars_for_preference


@shared_task(
    name="apps.matching.tasks.refresh_single_preference_matches",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def refresh_single_preference_matches(
    self: Task, preference_id: str
) -> dict[str, str | bool | int | list[str]]:
    """Recalculate and cache match summary for one saved preference."""
    preference = (
        MatchingPreference.objects.select_related("user", "city", "category", "brand")
        .filter(
            pk=preference_id, deleted_at__isnull=True, user__deleted_at__isnull=True
        )
        .first()
    )
    if preference is None:
        return {"preference_id": str(preference_id), "found": False, "matched_count": 0}

    with translation.override(preference.user.preferred_language):
        matched_qs = get_matching_cars_for_preference(preference)
        matched_count = matched_qs.count()
        top_car_ids = [
            str(car_id) for car_id in matched_qs.values_list("car_id", flat=True)[:20]
        ]

    summary = {
        "preference_id": str(preference.pk),
        "matched_count": matched_count,
        "top_car_ids": top_car_ids,
        "refreshed_at": timezone.now().isoformat(),
    }
    invalidate_preference_matches_cache(preference.pk)
    safe_cache_set(preference_summary_key(preference.pk), summary, timeout=SUMMARY_TTL)
    publish_matching_event(
        "preference.matches_refreshed",
        {
            "preference_id": str(preference.pk),
            "user_id": str(preference.user_id),
            "matched_count": matched_count,
        },
    )
    return summary


@shared_task(
    name="apps.matching.tasks.refresh_saved_matches",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def refresh_saved_matches(self: Task) -> int:
    """Periodic Celery Beat task: refresh match summaries for all active preferences."""
    preference_ids = list(
        MatchingPreference.objects.filter(
            deleted_at__isnull=True,
            user__deleted_at__isnull=True,
            user__is_active=True,
        ).values_list("pk", flat=True)
    )
    refreshed = 0
    for pref_id in preference_ids:
        result = refresh_single_preference_matches(str(pref_id))
        if result.get("matched_count") is not None:
            refreshed += 1
    return refreshed
