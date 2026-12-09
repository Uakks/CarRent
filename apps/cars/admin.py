# Django modules
from django.contrib.admin import (
    TabularInline,
    register,
)

# Project modules
from apps.abstracts.admin import TimestampedModelAdmin
from apps.cars.models import (
    AvailabilityBlock,
    Brand,
    Car,
    CarModel,
    CarPhoto,
    City,
)


@register(Brand)
class BrandAdmin(TimestampedModelAdmin):
    """
    Brand admin configuration class.
    """

    list_display = (
        "name",
        "created_at",
    )
    search_fields = (
        "name",
    )
    ordering = (
        "name",
    )
    list_per_page = 50


@register(CarModel)
class CarModelAdmin(TimestampedModelAdmin):
    """
    CarModel admin configuration class.
    """

    list_display = (
        "name",
        "brand",
        "created_at",
    )
    list_filter = (
        *TimestampedModelAdmin.list_filter,
        "brand",
    )
    list_select_related = (
        "brand",
    )
    search_fields = (
        "name",
        "brand__name",
    )
    autocomplete_fields = (
        "brand",
    )
    list_per_page = 50


@register(City)
class CityAdmin(TimestampedModelAdmin):
    """
    City admin configuration class.
    """

    list_display = (
        "name_en",
        "name_ru",
        "name_kk",
        "slug",
    )
    search_fields = (
        "name_en",
        "name_ru",
        "name_kk",
        "slug",
    )
    prepopulated_fields = {
        "slug": ("name_en",),
    }
    list_per_page = 50


class CarPhotoInline(TabularInline):
    """
    Photos of the car inside the car admin page.
    """

    model = CarPhoto
    fields = (
        "position",
        "image",
        "deleted_at",
    )
    readonly_fields = (
        "deleted_at",
    )
    extra = 0
    can_delete = False


class AvailabilityBlockInline(TabularInline):
    """
    Availability blocks of the car inside the car admin page.
    """

    model = AvailabilityBlock
    fields = (
        "starts_at",
        "ends_at",
        "reason",
        "deleted_at",
    )
    readonly_fields = (
        "deleted_at",
    )
    extra = 0
    can_delete = False


@register(Car)
class CarAdmin(TimestampedModelAdmin):
    """
    Car admin configuration class.
    """

    list_display = (
        "car_id",
        "model",
        "year",
        "owner",
        "city",
        "price_per_day",
        "currency",
        "status",
    )
    list_display_links = (
        "car_id",
        "model",
    )
    list_filter = (
        *TimestampedModelAdmin.list_filter,
        "status",
        "category",
        "city",
        "transmission",
        "fuel_type",
    )
    list_select_related = (
        "owner",
        "category",
        "model__brand",
        "city",
    )
    search_fields = (
        "model__brand__name",
        "model__name",
        "owner__email",
        "city__name_en",
        "vin",
        "=car_id",
    )
    autocomplete_fields = (
        "owner",
        "category",
        "model",
        "city",
    )
    readonly_fields = (
        *TimestampedModelAdmin.readonly_fields,
        "car_id",
    )
    ordering = (
        "price_per_day",
        "car_id",
    )
    inlines = (
        CarPhotoInline,
        AvailabilityBlockInline,
    )
    save_on_top = True
    list_per_page = 50
    fieldsets = (
        (
            "General information",
            {
                "fields": (
                    "owner",
                    "category",
                    "model",
                    "city",
                    "status",
                )
            },
        ),
        (
            "Vehicle details",
            {
                "fields": (
                    "vin",
                    "year",
                    "color",
                    ("transmission", "fuel_type"),
                    ("seats", "mileage_km"),
                )
            },
        ),
        (
            "Rental details",
            {
                "fields": (
                    ("price_per_day", "currency"),
                    "pickup_address",
                )
            },
        ),
        (
            "Descriptions",
            {
                "fields": (
                    "description_en",
                    "description_ru",
                    "description_kk",
                )
            },
        ),
        (
            "Date and time information",
            {
                "fields": (
                    "car_id",
                    "created_at",
                    "updated_at",
                    "deleted_at",
                ),
                "classes": ("collapse",),
            },
        ),
    )


@register(CarPhoto)
class CarPhotoAdmin(TimestampedModelAdmin):
    """
    CarPhoto admin configuration class.
    """

    list_display = (
        "car",
        "position",
        "image",
    )
    list_select_related = (
        "car__model__brand",
    )
    search_fields = (
        "car__model__name",
        "car__vin",
        "image",
    )
    autocomplete_fields = (
        "car",
    )
    list_per_page = 50


@register(AvailabilityBlock)
class AvailabilityBlockAdmin(TimestampedModelAdmin):
    """
    AvailabilityBlock admin configuration class.
    """

    list_display = (
        "car",
        "starts_at",
        "ends_at",
        "reason",
    )
    list_filter = (
        *TimestampedModelAdmin.list_filter,
        "reason",
    )
    list_select_related = (
        "car__model__brand",
    )
    search_fields = (
        "car__model__name",
        "car__vin",
        "reason",
    )
    autocomplete_fields = (
        "car",
    )
    date_hierarchy = "starts_at"
    list_per_page = 50
