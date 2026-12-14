from CarRent.base import *  # noqa: F403

CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
RATE_LIMIT_REDIS_URL = None
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
TRANSLATION_API_KEY = ''
RATELIMIT_ENABLE = False
