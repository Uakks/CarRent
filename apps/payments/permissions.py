from typing import Any

from django.utils.translation import gettext_lazy
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request as DRFRequest

from apps.payments.models import Payment, Refund


class IsPaymentOwnerOrAdmin(BasePermission):
    """
    Allow access only to the renter who owns the order,
    the car owner (read-only), or staff/superusers.
    """

    message = gettext_lazy("Permission denied! You do not own this payment.")

    def has_object_permission(
        self, request: DRFRequest, view: Any, obj: Payment
    ) -> bool:
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if user.is_staff or user.is_superuser:
            return True
        if obj.order.renter_id == user.pk:
            return True
        if request.method in SAFE_METHODS and obj.order.car.owner_id == user.pk:
            return True
        return False


class IsRefundOwnerOrAdmin(BasePermission):
    """Allow access only to the payment owner (order renter) or staff/superusers."""

    message = gettext_lazy("Permission denied! You do not own this refund.")

    def has_object_permission(
        self, request: DRFRequest, view: Any, obj: Refund
    ) -> bool:
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if user.is_staff or user.is_superuser:
            return True
        return obj.payment.order.renter_id == user.pk
