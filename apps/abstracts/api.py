from django.utils import translation
from rest_framework.viewsets import ModelViewSet

from .localization import activate_user_language
from .rate_limits import rate_limit

class ActiveModelViewSet(ModelViewSet):
    lookup_value_regex = r'[0-9a-fA-F]{32}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}'

    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)

    def dispatch(self, request, *args, **kwargs):
        with translation.override(translation.get_language()):
            return super().dispatch(request, *args, **kwargs)

    @rate_limit(scope='ip', requests=300)
    def perform_authentication(self, request):
        super().perform_authentication(request)
        if request.user.is_authenticated:
            activate_user_language(request._request, request.user)

    @rate_limit(scope='user_or_ip', requests=120)
    def check_permissions(self, request):
        return super().check_permissions(request)
