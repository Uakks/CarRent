from django.contrib.auth.backends import ModelBackend

from .models import CustomUser


def is_authenticatable_user(user: CustomUser | None) -> bool:
    return user is not None and user.is_active and user.deleted_at is None


class ActiveUserBackend(ModelBackend):
    def user_can_authenticate(self, user: CustomUser) -> bool:
        return is_authenticatable_user(user)
