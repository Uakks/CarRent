from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.abstracts.models import UUIDModel


class MatchingPreference(UUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="matching_preferences",
    )
    city = models.ForeignKey(
        "cars.City",
        on_delete=models.SET_NULL,
        related_name="matching_preferences",
        null=True,
        blank=True,
    )
    category = models.ForeignKey(
        "categories.Category",
        on_delete=models.SET_NULL,
        related_name="matching_preferences",
        null=True,
        blank=True,
    )
    brand = models.ForeignKey(
        "cars.Brand",
        on_delete=models.SET_NULL,
        related_name="matching_preferences",
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=100)
    min_daily_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    max_daily_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    min_year = models.PositiveSmallIntegerField(null=True, blank=True)
    min_seats = models.PositiveSmallIntegerField(null=True, blank=True)
    transmission = models.CharField(max_length=20, null=True, blank=True)
    fuel_type = models.CharField(max_length=20, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("user", "name"), name="matching_unique_user_name"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    min_daily_price__gte=0,
                    max_daily_price__gte=0,
                    min_daily_price__lte=models.F("max_daily_price"),
                ),
                name="matching_valid_daily_prices",
                violation_error_message=(
                    "Enter nonnegative prices and a maximum at least as high "
                    "as the minimum."
                ),
            ),
        ]

    def __str__(self) -> str:
        return self.name
