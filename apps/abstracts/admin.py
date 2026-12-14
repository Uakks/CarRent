from django.contrib import admin
from django.contrib.auth import get_permission_codename
from django.db.models import Model, QuerySet
from django.http import HttpRequest
from django.utils import timezone
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _, ngettext


class ArchivedFilter(admin.SimpleListFilter):
    title = _("Archived")
    parameter_name = "archived"

    def lookups(
        self, request: HttpRequest, model_admin: admin.ModelAdmin,
    ) -> tuple[tuple[str, Promise], ...]:
        return (("no", _("Unarchived")), ("yes", _("Archived")))

    def queryset(self, request: HttpRequest, queryset: QuerySet) -> QuerySet:
        if self.value() == "no":
            return queryset.filter(deleted_at__isnull=True)
        if self.value() == "yes":
            return queryset.filter(deleted_at__isnull=False)
        return queryset


class TimestampedModelAdminMixin:
    readonly_fields = ("created_at", "updated_at", "deleted_at")
    list_filter = (ArchivedFilter,)
    actions = ("archive_selected", "restore_selected")

    def has_delete_permission(self, request: HttpRequest, obj: Model | None = None) -> bool:
        return False

    def has_archive_permission(self, request: HttpRequest) -> bool:
        opts = self.opts
        codename = get_permission_codename("delete", opts)
        return request.user.has_perm(f"{opts.app_label}.{codename}")

    @admin.action(permissions=["archive"], description=_("Archive selected records"))
    def archive_selected(self, request: HttpRequest, queryset: QuerySet) -> None:
        now = timezone.now()
        count = queryset.filter(deleted_at__isnull=True).update(
            deleted_at=now, updated_at=now
        )
        message = ngettext("Archived %(count)d record.", "Archived %(count)d records.", count)
        self.message_user(request, message % {"count": count})

    @admin.action(permissions=["change"], description=_("Restore selected records"))
    def restore_selected(self, request: HttpRequest, queryset: QuerySet) -> None:
        count = queryset.filter(deleted_at__isnull=False).update(
            deleted_at=None, updated_at=timezone.now()
        )
        message = ngettext("Restored %(count)d record.", "Restored %(count)d records.", count)
        self.message_user(request, message % {"count": count})


class TimestampedModelAdmin(TimestampedModelAdminMixin, admin.ModelAdmin):
    pass
