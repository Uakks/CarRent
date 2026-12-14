from celery import Task, group, shared_task
from django.conf import settings
from django.core.cache import cache
from django.db.models import Q

from apps.abstracts.localization import TranslationUnavailable, translate_text
from apps.abstracts.models import Language

from .models import Review


def invalidate_reviews_cache() -> None:
    if hasattr(cache, "delete_pattern"):
        cache.delete_pattern("reviews:list:*")
    else:
        cache.clear()


@shared_task(bind=True, name="reviews.translate_review", max_retries=3)
def translate_review(self: Task, review_id: str) -> int:
    review = Review.objects.filter(pk=review_id, deleted_at__isnull=True).first()
    source = review and review.original_language
    text = review and getattr(review, f"comment_{source}")
    if not (settings.TRANSLATION_API_KEY and text):
        return 0

    translations = {}
    for code in Language.values:
        if code != source and not getattr(review, f"comment_{code}"):
            try:
                translations[f"comment_{code}"] = translate_text(text, source, code)
            except TranslationUnavailable:
                raise self.retry(countdown=60 * 2**self.request.retries)

    if Review.objects.filter(pk=review.pk, updated_at=review.updated_at).update(
        **translations
    ):
        invalidate_reviews_cache()
    return len(translations)


@shared_task(name="apps.reviews.tasks.translate_pending_reviews")
def translate_pending_reviews(limit: int = 200) -> int:
    has_text, missing = Q(), Q()
    for code in Language.values:
        has_text |= Q(original_language=code, **{f"comment_{code}__isnull": False})
        missing |= Q(**{f"comment_{code}__isnull": True})
    ids = Review.objects.filter(has_text, missing, deleted_at__isnull=True).values_list(
        "pk", flat=True
    )[:limit]
    group(translate_review.s(str(pk)) for pk in ids).apply_async()
    return len(ids)
