from django.apps import AppConfig


class CarsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.cars"  # Адрес приложения: где оно лежит
    verbose_name = "Cars"
