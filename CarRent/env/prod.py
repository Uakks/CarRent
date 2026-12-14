from decouple import Csv, config

from CarRent.base import *  # noqa: F403

DEBUG = False

ALLOWED_HOSTS = config('CRM_ALLOWED_HOSTS', cast=Csv())
EMAIL_BACKEND = config(
    'CRM_EMAIL_BACKEND', default='django.core.mail.backends.smtp.EmailBackend'
)

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': config('CRM_POSTGRES_DB'),
        'USER': config('CRM_POSTGRES_USER'),
        'PASSWORD': config('CRM_POSTGRES_PASSWORD'),
        'HOST': config('CRM_POSTGRES_HOST', default='localhost'),
        'PORT': config('CRM_POSTGRES_PORT', default=5432, cast=int),
    }
}
