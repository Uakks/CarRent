from typing import Any

from django.utils.translation import gettext_lazy
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request as DRFRequest


class CategoryPermission(BasePermission):
    """Public read access; only staff/superusers can create, edit, or delete."""

    message = gettext_lazy("Only administrators can modify categories.")

    def has_permission(self, request: DRFRequest, view: Any) -> bool:
        if request.method in SAFE_METHODS:
            return True
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_staff or request.user.is_superuser)
        )

    def has_object_permission(self, request: DRFRequest, view: Any, obj: Any) -> bool:
        if request.method in SAFE_METHODS:
            return True
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_staff or request.user.is_superuser)
        )
