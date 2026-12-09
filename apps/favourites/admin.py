# Django modules
from django.contrib.admin import register

# Project modules
from apps.abstracts.admin import TimestampedModelAdmin
from apps.favourites.models import Favourite


@register(Favourite)
class FavouriteAdmin(TimestampedModelAdmin):
    """
    Favourite admin configuration class.
    """

    list_display = (
        "id",
        "user",
        "car",
        "availability_snapshot",
        "availability_checked_at",
        "created_at",
        "deleted_at",
    )
    list_display_links = (
        "id",
        "user",
    )
    list_filter = (
        *TimestampedModelAdmin.list_filter,
        "availability_snapshot",
    )
    search_fields = (
        "id__exact",
        "user__email",
        "car__vin",
        "car__model__name",
        "car__model__brand__name",
    )
    autocomplete_fields = (
        "user",
        "car",
    )
    list_select_related = (
        "user",
        "car__model__brand",
    )
    readonly_fields = (
        *TimestampedModelAdmin.readonly_fields,
        "availability_snapshot",
        "availability_checked_at",
    )
    date_hierarchy = "created_at"
    ordering = (
        "-created_at",
    )
    list_per_page = 50
    fieldsets = (
        (
            "General information",
            {
                "fields": (
                    "user",
                    "car",
                )
            },
        ),
        (
            "Availability",
            {
                "fields": (
                    "availability_snapshot",
                    "availability_checked_at",
                )
            },
        ),
        (
            "Date and time information",
            {
                "fields": (
                    "created_at",
                    "updated_at",
                    "deleted_at",
                )
            },
        ),
    )
