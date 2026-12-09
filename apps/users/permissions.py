from rest_framework.permissions import BasePermission


class UserPermission(BasePermission):
    def has_permission(self, request, view):
        if view.action == 'create':
            return True
        if view.action == 'list':
            return request.user.is_superuser
        return request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        if view.action == 'destroy' and obj.is_superuser:
            return False
        return request.user.is_superuser or request.user.pk == obj.pk
