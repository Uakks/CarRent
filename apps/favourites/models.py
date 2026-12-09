# Django modules
from django.conf import settings
from django.db.models import (
    BooleanField,
    DateTimeField,
    ForeignKey,
    Index,
    Q,
    UniqueConstraint,
    CASCADE,
)

# Project modules
from apps.abstracts.models import UUIDModel


class Favourite(UUIDModel):
    """
    Favourite database (table) model. A car saved by a user.
    """

    user = ForeignKey(
        to=settings.AUTH_USER_MODEL,
        on_delete=CASCADE,
        related_name="favourites",
    )
    car = ForeignKey(
        to="cars.Car",
        on_delete=CASCADE,
        related_name="favourites",
    )
    # Filled by Celery: was the car available at availability_checked_at
    availability_snapshot = BooleanField(
        null=True,
        editable=False,
    )
    availability_checked_at = DateTimeField(
        null=True,
        editable=False,
    )

    class Meta:
        """Customization of the model's meta data."""

        ordering = ("-created_at",)
        constraints = [
            # Only one not deleted favourite per user and car.
            # A deleted favourite can be restored or added again.
            UniqueConstraint(
                fields=("user", "car"),
                condition=Q(deleted_at__isnull=True),
                name="favourite_unique_user_car",
            ),
        ]
        indexes = [
            Index(
                fields=("user", "created_at"),
                name="favourite_user_created_idx",
            ),
        ]

    def __str__(self) -> str:
        """Returns the string representation of the object."""
        return f"{self.user} · {self.car}"
