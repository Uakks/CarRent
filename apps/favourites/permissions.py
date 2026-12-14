# Python modules
from typing import Any

from django.utils.translation import gettext_lazy as _
# Django REST Framework
from rest_framework.permissions import BasePermission
from rest_framework.request import Request as DRFRequest

# Project modules
from apps.favourites.models import Favourite


class IsFavouriteOwner(BasePermission):
    """
    Allow access only for the user who saved the favourite (or staff).
    """

    message = _("Permission denied! This favourite belongs to another user.")

    def has_object_permission(self, request: DRFRequest, view: Any, obj: Favourite) -> bool:
        """Returns True if the favourite belongs to the user or the user is staff."""
        user: Any = request.user
        return bool(
            user and
            user.is_authenticated and
            (user.is_staff or obj.user_id == user.pk)
        )
