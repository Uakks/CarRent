from typing import cast

from django.utils.translation import gettext_lazy as _
from rest_framework.request import Request
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed
from rest_framework_simplejwt.tokens import Token

from apps.abstracts.localization import activate_user_language

from .backends import is_authenticatable_user
from .models import CustomUser


class ActiveUserJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token: Token) -> CustomUser:
        user = cast(CustomUser, super().get_user(validated_token))
        if not is_authenticatable_user(user):
            raise AuthenticationFailed(_('User is inactive'), code='user_inactive')
        return user

    def authenticate(self, request: Request) -> tuple[CustomUser, Token] | None:
        credentials = super().authenticate(request)
        if credentials is not None:
            user, _token = credentials
            activate_user_language(request._request, user)
        return cast(tuple[CustomUser, Token] | None, credentials)
