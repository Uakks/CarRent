# Python modules
from typing import Any

# Django REST Framework
from rest_framework.permissions import BasePermission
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

    message = "Permission denied! You don't own this car."

    def has_object_permission(self, request: DRFRequest, view: Any, obj: Car) -> bool:
        """Returns True if the user owns the car or is staff."""
        return may_manage_car(user=request.user, car=obj)
