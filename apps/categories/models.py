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

    def __str__(self):
        return self.name_en
