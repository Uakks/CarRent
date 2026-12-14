from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.viewsets import ViewSet

from .models import Review


class IsReviewAuthorOrAdmin(BasePermission):
    def has_object_permission(
        self, request: Request, view: ViewSet, obj: Review
    ) -> bool:
        if view.action == "destroy" and request.user.is_superuser:
            return True
        return obj.order.renter_id == request.user.pk
