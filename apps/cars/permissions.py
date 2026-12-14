# Python modules
from typing import Any

from django.utils.translation import gettext_lazy as _
# Django REST Framework
from rest_framework.permissions import (
    SAFE_METHODS,
    BasePermission,
)
from rest_framework.request import Request as DRFRequest

# Project modules
from apps.cars.models import Car


def may_manage_car(user: Any, car: Car) -> bool:
    """True if the user is the owner of the car or a staff member."""
    return bool(
        user and
        user.is_authenticated and
        (user.is_staff or car.owner_id == user.pk)
    )


class IsCarOwnerOrStaff(BasePermission):
    """
    Allow access only for the owner of the car or a staff member.
    """

    message = _("Permission denied! You don't own this car.")

    def has_object_permission(self, request: DRFRequest, view: Any, obj: Car) -> bool:
        """Returns True if the user owns the car or is staff."""
        return may_manage_car(user=request.user, car=obj)


class IsCarRecordOwnerOrStaff(BasePermission):
    """
    Allow access to car photos and availability blocks only
    for the owner of their car or a staff member.
    """

    message = _("Permission denied! You can only manage records of your own cars.")

    def has_object_permission(self, request: DRFRequest, view: Any, obj: Any) -> bool:
        """Returns True if the user owns the car of the record or is staff."""
        return may_manage_car(user=request.user, car=obj.car)


class IsStaffOrReadOnly(BasePermission):
    """
    Allow read requests for everyone and changes only for staff members.
    Used for catalogue references (brands, car models, cities).
    """

    message = _("Permission denied! Only staff can change the catalogue.")

    def has_permission(self, request: DRFRequest, view: Any) -> bool:
        """Returns True for safe methods or staff users."""
        return bool(
            request.method in SAFE_METHODS or
            (request.user and request.user.is_staff)
        )
