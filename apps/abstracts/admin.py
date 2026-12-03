from django.contrib import admin
from django.contrib.auth import get_permission_codename
from django.utils import timezone


class ArchivedFilter(admin.SimpleListFilter):
    title = "archived"
    parameter_name = "archived"

    def lookups(self, request, model_admin):
        return (("no", "Unarchived"), ("yes", "Archived"))

    def queryset(self, request, queryset):
        if self.value() == "no":
            return queryset.filter(deleted_at__isnull=True)
        if self.value() == "yes":
            return queryset.filter(deleted_at__isnull=False)
        return queryset


class TimestampedModelAdminMixin:
    readonly_fields = ("created_at", "updated_at", "deleted_at")
    list_filter = (ArchivedFilter,)
    actions = ("archive_selected", "restore_selected")

    def has_delete_permission(self, request, obj=None):
        return False

    def has_archive_permission(self, request):
        opts = self.opts
        codename = get_permission_codename("delete", opts)
        return request.user.has_perm(f"{opts.app_label}.{codename}")

    @admin.action(permissions=["archive"], description="Archive selected records")
    def archive_selected(self, request, queryset):
        now = timezone.now()
        count = queryset.filter(deleted_at__isnull=True).update(
            deleted_at=now, updated_at=now
        )
        self.message_user(request, f"Archived {count} records.")

    @admin.action(permissions=["change"], description="Restore selected records")
    def restore_selected(self, request, queryset):
        count = queryset.filter(deleted_at__isnull=False).update(
            deleted_at=None, updated_at=timezone.now()
        )
        self.message_user(request, f"Restored {count} records.")


class TimestampedModelAdmin(TimestampedModelAdminMixin, admin.ModelAdmin):
    pass
