from django.contrib.auth.backends import ModelBackend


def is_authenticatable_user(user):
    return user is not None and user.is_active and user.deleted_at is None


class ActiveUserBackend(ModelBackend):
    def user_can_authenticate(self, user):
        return is_authenticatable_user(user)
