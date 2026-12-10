from rest_framework.permissions import BasePermission


class IsReviewAuthorOrAdmin(BasePermission):
    def has_object_permission(self, request, view, obj):
        if view.action == "destroy" and request.user.is_superuser:
            return True
        return obj.order.renter_id == request.user.pk