from django.utils.translation import gettext_lazy as _
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed

from apps.abstracts.localization import activate_user_language

from .backends import is_authenticatable_user


class ActiveUserJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if not is_authenticatable_user(user):
            raise AuthenticationFailed(_('User is inactive'), code='user_inactive')
        return user

    def authenticate(self, request):
        credentials = super().authenticate(request)
        if credentials is not None:
            user, _token = credentials
            activate_user_language(request._request, user)
        return credentials
