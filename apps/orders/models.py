from decimal import Decimal

from django.conf import settings
from django.core.validators import MinLengthValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.abstracts.models import UUIDModel


class RentalOrder(UUIDModel):
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        CONFIRMED = "confirmed", _("Confirmed")
        ACTIVE = "active", _("Active")
        COMPLETED = "completed", _("Completed")
        CANCELLED = "cancelled", _("Cancelled")
        EXPIRED = "expired", _("Expired")

    renter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="rental_orders",
    )
    car = models.ForeignKey(
        "cars.Car",
        on_delete=models.PROTECT,
        related_name="rental_orders",
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    billable_days = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    price_per_day = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=3, validators=[MinLengthValidator(3)])
    pickup_location = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    hold_expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")),
                name="rental_order_ends_after_start",
            ),
            models.CheckConstraint(
                condition=models.Q(billable_days__gt=0),
                name="rental_order_positive_days",
            ),
            models.CheckConstraint(
                condition=models.Q(price_per_day__gte=0, total_amount__gte=0),
                name="rental_order_nonnegative_prices",
            ),
        ]

    def __str__(self) -> str:
        return f"Rental order {self.pk}"
    def transition(self, target: str, allowed_from: tuple[str, ...]) -> bool:
        now = timezone.now()
        updated = (
            type(self).objects.filter(pk=self.pk, deleted_at__isnull=True, status__in=allowed_from)
            .exclude(status=self.Status.PENDING, hold_expires_at__lte=now)
            .update(status=target, hold_expires_at=None, updated_at=now)
        )
        if updated:
            self.status, self.hold_expires_at = target, None
        return bool(updated)

    def mark_confirmed(self) -> bool:
        return self.transition(self.Status.CONFIRMED, (self.Status.PENDING,))
