from django.conf import settings
from django.db import models

from apps.abstracts.models import UUIDModel


class Favourite(UUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favourites"
    )
    car = models.ForeignKey(
        "cars.Car", on_delete=models.CASCADE, related_name="favourites"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("user", "car"), name="favourite_unique_user_car"
            ),
        ]

    def __str__(self):
        return f"{self.user} · {self.car}"
