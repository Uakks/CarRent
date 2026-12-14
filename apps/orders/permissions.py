from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from .models import RentalOrder


class IsOrderParticipant(BasePermission):
    def has_object_permission(self, request: Request, view: APIView, obj: RentalOrder) -> bool:
        user = request.user
        return user.is_superuser or user.pk in (obj.renter_id, obj.car.owner_id)


class IsOrderCarOwner(BasePermission):
    def has_object_permission(self, request: Request, view: APIView, obj: RentalOrder) -> bool:
        return request.user.is_superuser or obj.car.owner_id == request.user.pk
