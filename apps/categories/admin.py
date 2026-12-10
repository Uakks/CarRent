from django.contrib import admin
from django.utils.html import format_html
from django.utils.translation import gettext, gettext_lazy

from apps.abstracts.admin import TimestampedModelAdmin
from apps.categories.forms import CategoryAdminForm
from apps.categories.models import Category


@admin.register(Category)
class CategoryAdmin(TimestampedModelAdmin):
    form = CategoryAdminForm
    list_display = ("name_en", "name_ru", "name_kk", "slug", "status_badge")
    list_display_links = ("name_en", "slug")
    search_fields = ("name_en", "name_ru", "name_kk", "slug")
    prepopulated_fields = {"slug": ("name_en",)}
    list_per_page = 50

    def status_badge(self, instance: Category) -> str:
        if instance.deleted_at:
            return format_html(
                '<span style="color: red;">{}</span>', gettext("Deleted")
            )
        return format_html(
            '<span style="color: green;">{}</span>', gettext("Active")
        )

    status_badge.short_description = gettext_lazy("Status")
