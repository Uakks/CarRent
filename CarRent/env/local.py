from CarRent.base import *  # noqa: F403
from CarRent.base import INSTALLED_APPS, MIDDLEWARE

DEBUG = True

ALLOWED_HOSTS = ['localhost', '127.0.0.1', '[::1]']
INTERNAL_IPS = ['127.0.0.1', '::1']
INSTALLED_APPS = [*INSTALLED_APPS, 'debug_toolbar']
MIDDLEWARE = [*MIDDLEWARE, 'debug_toolbar.middleware.DebugToolbarMiddleware']
