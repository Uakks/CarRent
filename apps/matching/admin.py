from django.contrib import admin

from apps.abstracts.admin import TimestampedModelAdmin

from .forms import MatchingPreferenceAdminForm
from .models import MatchingPreference


@admin.register(MatchingPreference)
class MatchingPreferenceAdmin(TimestampedModelAdmin):
    form = MatchingPreferenceAdminForm
    list_display = (
        "name",
        "user",
        "city",
        "category",
        "brand",
        "min_daily_price",
        "max_daily_price",
        "updated_at",
    )
    list_filter = (
        *TimestampedModelAdmin.list_filter,
        ("city", admin.RelatedOnlyFieldListFilter),
        ("category", admin.RelatedOnlyFieldListFilter),
        "transmission",
        "fuel_type",
    )
    search_fields = (
        "id__exact",
        "name",
        "user__email",
        "brand__name",
        "city__name_en",
        "city__name_ru",
        "city__name_kk",
        "category__name_en",
        "category__name_ru",
        "category__name_kk",
    )
    autocomplete_fields = ("user", "city", "category", "brand")
    list_select_related = ("user", "city", "category", "brand")
    ordering = ("-updated_at",)
    fieldsets = (
        (None, {"fields": ("user", "name")}),
        (
            "Car filters",
            {
                "fields": (
                    "city",
                    "category",
                    "brand",
                    ("min_daily_price", "max_daily_price"),
                    ("min_year", "min_seats"),
                    ("transmission", "fuel_type"),
                ),
            },
        ),
        ("Timestamps", {"fields": ("created_at", "updated_at", "deleted_at")}),
    )
