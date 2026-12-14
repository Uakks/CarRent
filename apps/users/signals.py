from typing import Any

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.abstracts.localization import cache_preferred_language

from .models import CustomUser


@receiver(post_save, sender=CustomUser)
def refresh_language_cache(
    sender: type[CustomUser],
    instance: CustomUser,
    using: str,
    raw: bool,
    update_fields: frozenset[str] | None,
    **kwargs: Any,
) -> None:
    if not raw and (update_fields is None or 'preferred_language' in update_fields):
        user_id, language = instance.pk, instance.preferred_language
        transaction.on_commit(lambda: cache_preferred_language(user_id, language), using=using)
