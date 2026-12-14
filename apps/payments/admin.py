from django.contrib import admin
from django.http import HttpRequest

from apps.abstracts.admin import TimestampedModelAdmin

from .models import Payment, Refund


class RefundInline(admin.TabularInline):
    model = Refund
    fields = ("amount", "provider_refund_id", "reason", "status", "created_at")
    readonly_fields = fields
    show_change_link = True
    extra = 0
    can_delete = False

    def has_add_permission(self, request: HttpRequest, obj: Payment | None = None) -> bool:
        return False


@admin.register(Payment)
class PaymentAdmin(TimestampedModelAdmin):
    list_display = (
        "payment_id",
        "order",
        "amount",
        "currency",
        "provider",
        "status",
        "paid_at",
        "created_at",
    )
    list_filter = (
        "status", "provider", "currency", "created_at", "start_datetime", "paid_at"
    ) + TimestampedModelAdmin.list_filter
    search_fields = (
        "id__exact",
        "idempotency_key__exact",
        "provider_payment_id",
        "order__id__exact",
        "order__renter__email",
    )
    readonly_fields = TimestampedModelAdmin.readonly_fields + (
        "payment_id",
        "idempotency_key",
        "status",
        "paid_at",
    )
    autocomplete_fields = ("order",)
    list_select_related = ("order",)
    date_hierarchy = "created_at"
    inlines = (RefundInline,)


@admin.register(Refund)
class RefundAdmin(TimestampedModelAdmin):
    list_display = ("id", "payment", "amount", "status", "reason", "created_at")
    list_filter = ("status", "reason", "created_at") + TimestampedModelAdmin.list_filter
    search_fields = (
        "id__exact", "idempotency_key__exact", "provider_refund_id", "payment__id__exact"
    )
    readonly_fields = TimestampedModelAdmin.readonly_fields + ("idempotency_key",)
    autocomplete_fields = ("payment",)
    list_select_related = ("payment",)
    date_hierarchy = "created_at"
