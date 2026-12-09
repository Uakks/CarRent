from rest_framework.permissions import BasePermission


class IsMatchingPreferenceOwner(BasePermission):
    """Allow access only to authenticated users and only to their own preferences."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or obj.user_id == request.user.pk)
        )
