from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.db.models import QuerySet
from django.http import HttpRequest

from apps.abstracts.admin import TimestampedModelAdminMixin

from .models import CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(TimestampedModelAdminMixin, UserAdmin):
    ordering = ("email",)
    list_display = (
        "email",
        "first_name",
        "last_name",
        "phone",
        "preferred_language",
        "is_staff",
        "is_active",
    )
    list_filter = TimestampedModelAdminMixin.list_filter + (
        "is_staff",
        "is_superuser",
        "is_active",
        "preferred_language",
        "groups",
    )
    search_fields = ("email", "first_name", "last_name", "phone", "id__exact")
    readonly_fields = (
        "id",
        "last_login",
        "date_joined",
    ) + TimestampedModelAdminMixin.readonly_fields
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            "Personal information",
            {"fields": ("first_name", "last_name", "phone", "preferred_language")},
        ),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            "History",
            {
                "fields": (
                    "id",
                    "date_joined",
                    "last_login",
                    "created_at",
                    "updated_at",
                    "deleted_at",
                ),
                "classes": ("collapse",),
            },
        ),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "first_name",
                    "last_name",
                    "phone",
                    "preferred_language",
                    "usable_password",
                    "password1",
                    "password2",
                ),
            },
        ),
    )

    @admin.action(permissions=["archive"], description="Archive selected records")
    def archive_selected(
        self, request: HttpRequest, queryset: QuerySet[CustomUser]
    ) -> None:
        super().archive_selected(request, queryset.exclude(pk=request.user.pk))
