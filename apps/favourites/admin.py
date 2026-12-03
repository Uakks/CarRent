from django.contrib import admin

from apps.abstracts.admin import TimestampedModelAdmin

from .models import Favourite


@admin.register(Favourite)
class FavouriteAdmin(TimestampedModelAdmin):
    list_display = ("user", "car", "created_at", "deleted_at")
    search_fields = (
        "id__exact",
        "user__email",
        "car__vin",
        "car__model__name",
        "car__model__brand__name",
    )
    autocomplete_fields = ("user", "car")
    list_select_related = ("user", "car__model__brand")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
