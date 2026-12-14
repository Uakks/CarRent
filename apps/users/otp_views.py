from typing import Any

from django.utils.translation import gettext_lazy as _
from kombu.exceptions import OperationalError
from redis import RedisError
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.viewsets import ViewSet
from rest_framework_simplejwt.tokens import RefreshToken

from apps.abstracts.decorators import validate_serializer_data
from apps.abstracts.rate_limits import rate_limit

from .models import CustomUser
from .otp import REQUEST_COOLDOWN, eligible_otp_user, reserve_otp_request, verify_otp
from .tasks import deliver_otp


class OTPRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)

    def validate_email(self, email: str) -> str:
        return CustomUser.objects.normalize_email(email)


class OTPVerificationSerializer(OTPRequestSerializer):
    code = serializers.RegexField(r'\A[0-9]{8}\Z', write_only=True)


class OTPUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = _('Sign-in codes are temporarily unavailable.')


class OTPViewSet(ViewSet):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    @action(detail=False, methods=['post'], url_path='request', url_name='request')
    @rate_limit(scope='ip', requests=5)
    @validate_serializer_data(OTPRequestSerializer)
    def request_code(
        self, request: Request, *, validated_data: dict[str, str], **kwargs: Any,
    ) -> Response:
        email = validated_data['email']
        try:
            if reserve_otp_request(email):
                deliver_otp.apply_async(args=(email,), expires=REQUEST_COOLDOWN)
        except (RedisError, OperationalError) as exc:
            raise OTPUnavailable() from exc
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=['post'])
    @rate_limit(scope='ip', requests=20)
    @validate_serializer_data(OTPVerificationSerializer)
    def verify(
        self, request: Request, *, validated_data: dict[str, str], **kwargs: Any,
    ) -> Response:
        user = eligible_otp_user(validated_data['email'])
        try:
            if user is not None and verify_otp(user, validated_data['code']):
                refresh = RefreshToken.for_user(user)
                return Response(
                    {'access': str(refresh.access_token), 'refresh': str(refresh)},
                    headers={'Cache-Control': 'no-store'},
                )
        except RedisError as exc:
            raise OTPUnavailable() from exc
        raise ValidationError({'code': _('The sign-in code is invalid or has expired.')})
