from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.viewsets import ViewSet

from .models import MatchingPreference


class IsMatchingPreferenceOwner(BasePermission):
    """Allow access only to authenticated users and only to their own preferences."""

    def has_permission(self, request: Request, view: ViewSet) -> bool:
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(
        self, request: Request, view: ViewSet, obj: MatchingPreference
    ) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or obj.user_id == request.user.pk)
        )
