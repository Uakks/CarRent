from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.viewsets import ViewSet

from .models import CustomUser


class UserPermission(BasePermission):
    def has_permission(self, request: Request, view: ViewSet) -> bool:
        if view.action == 'create':
            return True
        if view.action == 'list':
            return request.user.is_superuser
        return request.user.is_authenticated

    def has_object_permission(self, request: Request, view: ViewSet, obj: CustomUser) -> bool:
        if view.action == 'destroy' and obj.is_superuser:
            return False
        return request.user.is_superuser or request.user.pk == obj.pk
