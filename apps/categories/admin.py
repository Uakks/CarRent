from django.contrib import admin

from apps.abstracts.admin import TimestampedModelAdmin

from .models import Category


@admin.register(Category)
class CategoryAdmin(TimestampedModelAdmin):
    list_display = ("name_en", "name_ru", "name_kk", "slug")
    search_fields = ("name_en", "name_ru", "name_kk", "slug")
    prepopulated_fields = {"slug": ("name_en",)}
