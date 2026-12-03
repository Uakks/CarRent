from django.contrib import admin

from apps.abstracts.admin import TimestampedModelAdmin

from .models import RentalOrder


@admin.register(RentalOrder)
class RentalOrderAdmin(TimestampedModelAdmin):
    list_display = (
        "id",
        "renter",
        "car",
        "starts_at",
        "ends_at",
        "total_amount",
        "currency",
        "status",
    )
    list_filter = ("status", "currency", "starts_at") + TimestampedModelAdmin.list_filter
    search_fields = ("id__exact", "renter__email", "car__vin", "car__model__name")
    autocomplete_fields = ("renter", "car")
    list_select_related = ("renter", "car__model__brand")
    date_hierarchy = "starts_at"
