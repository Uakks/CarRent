from typing import Any

from django.contrib.auth import update_session_auth_hash
from django.db import transaction
from django.db.models import QuerySet
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.abstracts.api import ActiveModelViewSet
from apps.abstracts.paginators import CustomPageNumberPagination
from apps.abstracts.rate_limits import rate_limit

from .models import CustomUser
from .permissions import UserPermission
from .serializers import (
    UserListFiltersSerializer,
    UserReadSerializer,
    UserWriteSerializer,
)
from .tasks import send_welcome_email


class UserViewSet(ActiveModelViewSet):
    queryset = CustomUser.objects.order_by('date_joined', 'pk')
    serializer_class = UserReadSerializer
    pagination_class = CustomPageNumberPagination
    permission_classes = (UserPermission,)

    def get_serializer_class(
        self,
    ) -> type[UserReadSerializer] | type[UserWriteSerializer]:
        if self.request.method in ("POST", "PUT", "PATCH"):
            return UserWriteSerializer
        return UserReadSerializer

    def get_queryset(self) -> QuerySet[CustomUser]:
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            if self.action in ("list", "retrieve"):
                return queryset.prefetch_related("groups")
            return queryset
        return queryset.filter(pk=self.request.user.pk)

    def filter_queryset(
        self, queryset: QuerySet[CustomUser]
    ) -> QuerySet[CustomUser]:
        queryset = super().filter_queryset(queryset)
        if self.action != "list":
            return queryset

        serializer = UserListFiltersSerializer(data=self.request.query_params.dict())
        serializer.is_valid(raise_exception=True)
        filters = serializer.validated_data
        if "email" in filters:
            queryset = queryset.filter(email__iexact=filters["email"])
        if "is_active" in filters:
            queryset = queryset.filter(is_active=filters["is_active"])
        return queryset

    @rate_limit(scope='ip', requests=5)
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer: UserWriteSerializer) -> None:
        user = serializer.save()
        transaction.on_commit(
            lambda: send_welcome_email.delay(str(user.pk)), robust=True
        )

    def perform_update(self, serializer: UserWriteSerializer) -> None:
        own_password_change = (
            "password" in serializer.validated_data
            and self.request.user == serializer.instance
        )
        updated_user = serializer.save()
        if own_password_change:
            update_session_auth_hash(self.request, updated_user)

    @action(detail=False, methods=['get', 'patch'])
    def me(self, request: Request) -> Response:
        self.check_object_permissions(request, request.user)
        if request.method == 'PATCH':
            serializer = self.get_serializer(request.user, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            self.perform_update(serializer)
        else:
            serializer = self.get_serializer(request.user)
        return Response(serializer.data)
