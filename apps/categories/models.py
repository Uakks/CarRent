from __future__ import annotations

from django.db import models

from apps.abstracts.models import UUIDModel


class Category(UUIDModel):
    slug = models.SlugField(max_length=100, unique=True)
    name_en = models.CharField(max_length=100)
    name_ru = models.CharField(max_length=100)
    name_kk = models.CharField(max_length=100)
    description_en = models.TextField(null=True, blank=True)
    description_ru = models.TextField(null=True, blank=True)
    description_kk = models.TextField(null=True, blank=True)

    class Meta:
        ordering = ("name_en",)
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name_en


def category_statistics_queryset(
    queryset: models.QuerySet[Category],
) -> models.QuerySet[Category]:
    active_cars = models.Q(cars__deleted_at__isnull=True)
    return queryset.annotate(
        active_cars_count=models.Count("cars", filter=active_cars),
        avg_daily_price=models.Avg("cars__price_per_day", filter=active_cars),
    )
