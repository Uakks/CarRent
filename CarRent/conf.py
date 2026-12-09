from datetime import timedelta 

from decouple import config 

SECRET_KEY = config("CRM_SECRET_KEY", cast=str)
ENV_ID = config("CRM_ENV_ID", cast=str)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES" : (
                "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
        "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
}

SIMPLE_JWT = {
    "AUTH_HEADER_TYPES": ("JWT",),
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}