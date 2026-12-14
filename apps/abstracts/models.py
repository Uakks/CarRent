import uuid

from django.db import models, router
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Language(models.TextChoices):
    ENGLISH = "en", _("English")
    RUSSIAN = "ru", _("Russian")
    KAZAKH = "kk", _("Kazakh")


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    def delete(
        self, using: str | None = None, keep_parents: bool = False
    ) -> tuple[int, dict[str, int]]:
        if self._state.adding or self.pk is None:
            raise ValueError(
                f"{self.__class__.__name__} must be saved before deletion."
            )

        using = using or router.db_for_write(type(self), instance=self)
        now = timezone.now()
        count = (
            type(self)
            ._base_manager.using(using)
            .filter(pk=self.pk, deleted_at__isnull=True)
            .update(deleted_at=now, updated_at=now)
        )
        if count:
            self.deleted_at = self.updated_at = now
        return count, {self._meta.label: count} if count else {}


class UUIDModel(TimestampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


AbstractBaseModel = TimestampedModel
