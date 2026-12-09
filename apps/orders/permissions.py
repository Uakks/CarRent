from rest_framework.permissions import BasePermission


class IsOrderParticipant(BasePermission):
    def has_object_permission(self, request, view, obj):
        user = request.user
        return user.is_superuser or user.pk in (obj.renter_id, obj.car.owner_id)


class IsOrderCarOwner(BasePermission):
    def has_object_permission(self, request, view, obj):
        return request.user.is_superuser or obj.car.owner_id == request.user.pk