import uuid
from decimal import Decimal

from django.core.validators import MinLengthValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.abstracts.models import UUIDModel


class Payment(UUIDModel):
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        PAID = "paid", _("Paid")
        FAILED = "failed", _("Failed")
        CANCELLED = "cancelled", _("Cancelled")

    order = models.ForeignKey(
        "orders.RentalOrder",
        on_delete=models.PROTECT,
        related_name="payments",
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=3, validators=[MinLengthValidator(3)])
    provider = models.CharField(max_length=50, default="manual")
    provider_payment_id = models.CharField(max_length=150, null=True, blank=True)
    idempotency_key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)

    # The existing payment API exposes these timestamps.
    start_datetime = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "provider_payment_id"],
                name="payment_unique_provider_id",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gte=0),
                name="payment_nonnegative_amount",
            ),
        ]

    @property
    def payment_id(self) -> uuid.UUID:
        return self.pk

    @property
    def total_price(self) -> Decimal:
        return self.amount

    @total_price.setter
    def total_price(self, value: Decimal) -> None:
        self.amount = value

    @property
    def is_paid(self) -> bool:
        return self.status == self.Status.PAID

    def mark_as_paid(self) -> bool:
        paid_at = timezone.now()
        updated = type(self).objects.using(self._state.db).filter(
            pk=self.pk,
            status=self.Status.PENDING,
            deleted_at__isnull=True,
        ).update(status=self.Status.PAID, paid_at=paid_at, updated_at=paid_at)
        if updated:
            self.status = self.Status.PAID
            self.paid_at = paid_at
            self.updated_at = paid_at
        return bool(updated)

    def __str__(self) -> str:
        return f"Payment {self.pk}"


class Refund(UUIDModel):
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        SUCCEEDED = "succeeded", _("Succeeded")
        FAILED = "failed", _("Failed")
        CANCELLED = "cancelled", _("Cancelled")

    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    provider_refund_id = models.CharField(max_length=150, null=True, blank=True)
    idempotency_key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    reason = models.CharField(max_length=30)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["payment", "provider_refund_id"],
                name="refund_unique_provider_id",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="refund_positive_amount",
            ),
        ]

    def __str__(self) -> str:
        return f"Refund {self.pk}"
