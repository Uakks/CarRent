from django.contrib import admin

from apps.abstracts.admin import TimestampedModelAdmin

from .models import Review


@admin.register(Review)
class ReviewAdmin(TimestampedModelAdmin):
    list_display = ("order", "rating", "original_language", "created_at", "deleted_at")
    list_filter = (*TimestampedModelAdmin.list_filter, "rating", "original_language")
    search_fields = (
        "id__exact",
        "order__id__exact",
        "order__renter__email",
        "comment_en",
        "comment_ru",
        "comment_kk",
    )
    autocomplete_fields = ("order",)
    list_select_related = ("order",)
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    fieldsets = (
        (None, {"fields": ("order", "rating", "original_language")}),
        ("Comments", {"fields": ("comment_en", "comment_ru", "comment_kk")}),
        ("Timestamps", {"fields": ("created_at", "updated_at", "deleted_at")}),
    )
