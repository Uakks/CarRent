from django.contrib import admin

from apps.abstracts.admin import TimestampedModelAdmin

from .models import AvailabilityBlock, Brand, Car, CarModel, CarPhoto, City


@admin.register(Brand)
class BrandAdmin(TimestampedModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(CarModel)
class CarModelAdmin(TimestampedModelAdmin):
    list_display = ("name", "brand")
    list_filter = (*TimestampedModelAdmin.list_filter, "brand")
    list_select_related = ("brand",)
    search_fields = ("name", "brand__name")
    autocomplete_fields = ("brand",)


@admin.register(City)
class CityAdmin(TimestampedModelAdmin):
    list_display = ("name_en", "name_ru", "name_kk", "slug")
    search_fields = ("name_en", "name_ru", "name_kk", "slug")
    prepopulated_fields = {"slug": ("name_en",)}


class CarPhotoInline(admin.TabularInline):
    model = CarPhoto
    fields = ("position", "image", "deleted_at")
    readonly_fields = ("deleted_at",)
    extra = 0
    can_delete = False


class AvailabilityBlockInline(admin.TabularInline):
    model = AvailabilityBlock
    fields = ("starts_at", "ends_at", "reason", "deleted_at")
    readonly_fields = ("deleted_at",)
    extra = 0
    can_delete = False


@admin.register(Car)
class CarAdmin(TimestampedModelAdmin):
    list_display = (
        "model",
        "year",
        "owner",
        "city",
        "price_per_day",
        "currency",
        "status",
    )
    list_filter = (
        *TimestampedModelAdmin.list_filter,
        "status",
        "category",
        "city",
        "transmission",
        "fuel_type",
    )
    list_select_related = ("owner", "category", "model__brand", "city")
    search_fields = (
        "model__brand__name",
        "model__name",
        "owner__email",
        "city__name_en",
        "vin",
        "=car_id",
    )
    autocomplete_fields = ("owner", "category", "model", "city")
    readonly_fields = (*TimestampedModelAdmin.readonly_fields, "car_id")
    ordering = ("price_per_day", "car_id")
    inlines = (CarPhotoInline, AvailabilityBlockInline)
    fieldsets = (
        (None, {"fields": ("owner", "category", "model", "city", "status")}),
        (
            "Vehicle details",
            {
                "fields": (
                    "vin",
                    "year",
                    "color",
                    "transmission",
                    "fuel_type",
                    "seats",
                    "mileage_km",
                ),
            },
        ),
        ("Rental details", {"fields": ("price_per_day", "currency", "pickup_address")}),
        ("Descriptions", {"fields": ("description_en", "description_ru", "description_kk")}),
        (
            "History",
            {
                "fields": ("car_id", "created_at", "updated_at", "deleted_at"),
                "classes": ("collapse",),
            },
        ),
    )


@admin.register(CarPhoto)
class CarPhotoAdmin(TimestampedModelAdmin):
    list_display = ("car", "position", "image")
    list_select_related = ("car__model__brand",)
    search_fields = ("car__model__name", "car__vin", "image")
    autocomplete_fields = ("car",)


@admin.register(AvailabilityBlock)
class AvailabilityBlockAdmin(TimestampedModelAdmin):
    list_display = ("car", "starts_at", "ends_at", "reason")
    list_filter = (*TimestampedModelAdmin.list_filter, "reason")
    list_select_related = ("car__model__brand",)
    search_fields = ("car__model__name", "car__vin", "reason")
    autocomplete_fields = ("car",)
    date_hierarchy = "starts_at"
