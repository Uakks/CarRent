from pathlib import Path
from celery.schedules import crontab
from decouple import config

from CarRent.conf import REST_FRAMEWORK, SECRET_KEY, SIMPLE_JWT  # noqa: F401

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_URLCONF = "CarRent.urls"
AUTH_USER_MODEL = "users.CustomUser"
AUTHENTICATION_BACKENDS = ["apps.users.backends.ActiveUserBackend"]
WSGI_APPLICATION = "CarRent.wsgi.application"
ASGI_APPLICATION = "CarRent.asgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "static"
ADMIN_URL = config("CRM_ADMIN_URL", default="admin/")
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DJANGO_AND_THIRD_PARTY_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt",
]

PROJECT_APPS = [
    "apps.abstracts.apps.AbstractsConfig",
    "apps.users.apps.UsersConfig",
    "apps.categories.apps.CategoriesConfig",
    "apps.cars.apps.CarsConfig",
    "apps.orders.apps.OrdersConfig",
    "apps.payments.apps.PaymentsConfig",
    "apps.favourites.apps.FavouritesConfig",
    "apps.matching.apps.MatchingConfig",
    "apps.reviews.apps.ReviewsConfig",
]

INSTALLED_APPS = DJANGO_AND_THIRD_PARTY_APPS + PROJECT_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.abstracts.localization.PreferredLanguageMiddleware",
]
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

LANGUAGE_CODE = "en"
LANGUAGES = [
    ("en", "English"),
    ("ru", "Русский"),
    ("kk", "Қазақша"),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
TRANSLATION_API_KEY = config("CRM_TRANSLATION_API_KEY", default="")

REDIS_CACHE_URL = config("CRM_REDIS_CACHE_URL", default="redis://127.0.0.1:6379/1")
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_CACHE_URL,
        "KEY_PREFIX": "carrent",
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "SOCKET_CONNECT_TIMEOUT": 2,
            "SOCKET_TIMEOUT": 2,
        },
    },
}
RATELIMIT_USE_CACHE = "default"
RATE_LIMIT_REDIS_URL = REDIS_CACHE_URL

CELERY_BROKER_URL = config("CRM_CELERY_BROKER_URL", default="redis://127.0.0.1:6379/0")
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = TIME_ZONE

CELERY_BEAT_SCHEDULE = {
    "expire-rental-holds": {"task": "orders.expire_holds", "schedule": crontab()},
    "process-pending-refunds": {
        "task": "payments.process_pending_refunds",
        "schedule": 300,
    },
    "refresh-car-summaries": {
        "task": "apps.cars.tasks.refresh_car_summaries",
        "schedule": 600,
    },
    "refresh-category-statistics": {
        "task": "apps.categories.tasks.refresh_all_category_statistics",
        "schedule": 600,
    },
    "refresh-favourite-availability": {
        "task": "apps.favourites.tasks.refresh_favourite_availability",
        "schedule": 300,
    },
    "refresh-saved-matches": {
        "task": "apps.matching.tasks.refresh_saved_matches",
        "schedule": 600,
    },
    "translate-pending-reviews": {
        "task": "apps.reviews.tasks.translate_pending_reviews",
        "schedule": crontab(minute=0),
    },
    "clear-expired-sessions": {
        "task": "apps.users.tasks.clear_expired_sessions",
        "schedule": 86400,
    },
}

EMAIL_BACKEND = config(
    "CRM_EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend"
)
DEFAULT_FROM_EMAIL = config("CRM_FROM_EMAIL", default="CarRent <noreply@carrent.local>")

EMAIL_HOST = config("CRM_EMAIL_HOST", default="localhost")
EMAIL_PORT = config("CRM_EMAIL_PORT", default=587, cast=int)
EMAIL_HOST_USER = config("CRM_EMAIL_USER", default="")
EMAIL_HOST_PASSWORD = config("CRM_EMAIL_PASSWORD", default="")
EMAIL_USE_TLS = config("CRM_EMAIL_USE_TLS", default=True, cast=bool)
EMAIL_TIMEOUT = 15
