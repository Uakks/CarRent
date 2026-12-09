from django.contrib.auth import update_session_auth_hash
from django.db import transaction
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.abstracts.api import ActiveModelViewSet
from apps.abstracts.rate_limits import rate_limit

from .models import CustomUser
from .permissions import UserPermission
from .serializers import UserSerializer
from .tasks import send_welcome_email


class UserViewSet(ActiveModelViewSet):
    queryset = CustomUser.objects.order_by('date_joined', 'pk')
    serializer_class = UserSerializer
    permission_classes = (UserPermission,)

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        return queryset.filter(pk=self.request.user.pk)

    @rate_limit(scope='ip', requests=5)
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        user = serializer.save()
        transaction.on_commit(lambda: send_welcome_email.delay(str(user.pk)), robust=True)

    def perform_update(self, serializer):
        own_password_change = 'password' in serializer.validated_data and self.request.user == serializer.instance
        updated_user = serializer.save()
        if own_password_change:
            update_session_auth_hash(self.request, updated_user)

    @action(detail=False, methods=['get', 'patch'])
    def me(self, request):
        self.check_object_permissions(request, request.user)
        if request.method == 'PATCH':
            serializer = self.get_serializer(request.user, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            self.perform_update(serializer)
        else:
            serializer = self.get_serializer(request.user)
        return Response(serializer.data)