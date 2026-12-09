from celery import shared_task
from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.mail import send_mail
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from .models import CustomUser


@shared_task
def send_welcome_email(user_id):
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
def clear_expired_sessions():
    deleted, _ = Session.objects.filter(expire_date__lte=timezone.now()).delete()
    return deleted
