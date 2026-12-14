from celery import shared_task
from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.mail import send_mail
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from .models import CustomUser
from .otp import create_otp, eligible_otp_user


@shared_task
def send_welcome_email(user_id: str) -> int:
    user = CustomUser.objects.filter(pk=user_id, deleted_at__isnull=True, is_active=True).first()
    if user is None:
        return 0

    with translation.override(user.preferred_language):
        return send_mail(
            _('Welcome to CarRent'),
            _('Your CarRent account is ready. You can now browse cars and create a rental.'),
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
        )


@shared_task
def deliver_otp(email: str) -> int:
    user = eligible_otp_user(email)
    if user is None or (code := create_otp(user)) is None:
        return 0

    with translation.override(user.preferred_language):
        return send_mail(
            _('Your CarRent sign-in code'),
            _('Your sign-in code is %(code)s. It expires in five minutes.') % {'code': code},
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
        )


@shared_task
def clear_expired_sessions() -> int:
    deleted, _ = Session.objects.filter(expire_date__lte=timezone.now()).delete()
    return deleted
