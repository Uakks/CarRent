# Python modules
import uuid
from decimal import Decimal

# Django modules
from django.conf import settings
from django.core.validators import (
    FileExtensionValidator,
    MinValueValidator,
)
from django.db import models
from django.db.models import (
    CharField,
    CheckConstraint,
    DecimalField,
    ForeignKey,
    Index,
    PositiveIntegerField,
    PositiveSmallIntegerField,
    Q,
    TextChoices,
    TextField,
    UUIDField,
    PROTECT,
)
from django.utils.translation import gettext_lazy as _

# Project modules
from apps.abstracts.models import TimestampedModel, UUIDModel


class Brand(UUIDModel):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class CarModel(UUIDModel):
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="car_models")
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ("brand__name", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("brand", "name"),
                name="cars_unique_model_name_per_brand",
            ),
        ]

    def __str__(self):
        return f"{self.brand} {self.name}"


class City(UUIDModel):
    slug = models.SlugField(max_length=100, unique=True)
    name_en = models.CharField(max_length=100)
    name_ru = models.CharField(max_length=100)
    name_kk = models.CharField(max_length=100)

    class Meta:
        ordering = ("name_en",)
        verbose_name_plural = "cities"

    def __str__(self):
        return self.name_en


class Car(TimestampedModel):
    """
    Car database (table) model. A car listed for rent by its owner.
    """

    VIN_MAX_LEN = 17
    COLOR_MAX_LEN = 50
    CHOICE_MAX_LEN = 20
    CURRENCY_MAX_LEN = 3
    PRICE_MAX_DIGITS = 12
    PRICE_DECIMAL_PLACES = 2
    PRICE_MIN_VALUE = Decimal("0.00")

    class Status(TextChoices):
        """Car listing statuses."""

        ACTIVE = "active", _("Active")
        INACTIVE = "inactive", _("Inactive")

    class Transmission(TextChoices):
        """Car transmission types."""

        AUTOMATIC = "automatic", _("Automatic")
        MANUAL = "manual", _("Manual")
        UNKNOWN = "unknown", _("Unknown")

    class FuelType(TextChoices):
        """Car fuel types."""

        PETROL = "petrol", _("Petrol")
        GASOLINE = "gasoline", _("Gasoline")
        DIESEL = "diesel", _("Diesel")
        HYBRID = "hybrid", _("Hybrid")
        ELECTRIC = "electric", _("Electric")
        UNKNOWN = "unknown", _("Unknown")

    car_id = UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    owner = ForeignKey(
        to=settings.AUTH_USER_MODEL,
        on_delete=PROTECT,
        related_name="cars",
    )
    category = ForeignKey(
        to="categories.Category",
        on_delete=PROTECT,
        related_name="cars",
    )
    model = ForeignKey(
        to=CarModel,
        on_delete=PROTECT,
        related_name="cars",
    )
    city = ForeignKey(
        to=City,
        on_delete=PROTECT,
        related_name="cars",
    )
    vin = CharField(
        max_length=VIN_MAX_LEN,
        unique=True,
        null=True,
        blank=True,
    )
    year = PositiveSmallIntegerField()
    color = CharField(
        max_length=COLOR_MAX_LEN,
    )
    transmission = CharField(
        max_length=CHOICE_MAX_LEN,
        choices=Transmission.choices,
    )
    fuel_type = CharField(
        max_length=CHOICE_MAX_LEN,
        choices=FuelType.choices,
    )
    seats = PositiveSmallIntegerField()
    mileage_km = PositiveIntegerField()
    price_per_day = DecimalField(
        max_digits=PRICE_MAX_DIGITS,
        decimal_places=PRICE_DECIMAL_PLACES,
        validators=[MinValueValidator(PRICE_MIN_VALUE)],
    )
    currency = CharField(
        max_length=CURRENCY_MAX_LEN,
    )
    pickup_address = TextField()
    description_en = TextField(
        null=True,
        blank=True,
    )
    description_ru = TextField(
        null=True,
        blank=True,
    )
    description_kk = TextField(
        null=True,
        blank=True,
    )
    status = CharField(
        max_length=CHOICE_MAX_LEN,
        choices=Status.choices,
        default=Status.ACTIVE,
    )

    class Meta:
        """Customization of the model's meta data."""

        ordering = ("price_per_day", "car_id")
        constraints = [
            CheckConstraint(
                condition=Q(price_per_day__gte=0),
                name="cars_car_price_per_day_non_negative",
            ),
        ]
        indexes = [
            Index(
                fields=("status", "city", "price_per_day"),
                name="cars_car_status_city_price_idx",
            ),
            Index(
                fields=("owner", "status"),
                name="cars_car_owner_status_idx",
            ),
        ]

    def __str__(self) -> str:
        """Returns the string representation of the object."""
        return f"{self.year} {self.model}"

    @property
    def is_active(self) -> bool:
        """True if the car is listed and not deleted."""
        return self.status == self.Status.ACTIVE and self.deleted_at is None


class CarPhoto(UUIDModel):
    car = models.ForeignKey(Car, on_delete=models.CASCADE, related_name="photos")
    image = models.FileField(
        upload_to="cars/photos/",
        max_length=255,
        validators=[
            FileExtensionValidator(
                allowed_extensions=("avif", "gif", "jpeg", "jpg", "png", "webp"),
            ),
        ],
    )
    position = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ("position",)
        constraints = [
            models.UniqueConstraint(
                fields=("car", "position"),
                name="cars_unique_photo_position_per_car",
            ),
        ]

    def __str__(self):
        return f"{self.car} photo {self.position}"


class AvailabilityBlock(UUIDModel):
    car = models.ForeignKey(
        Car,
        on_delete=models.CASCADE,
        related_name="availability_blocks",
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    reason = models.CharField(max_length=30)

    class Meta:
        ordering = ("starts_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")),
                name="cars_availability_end_after_start",
                violation_error_message="The end time must be after the start time.",
            ),
        ]

    def __str__(self):
        return f"{self.car} — {self.reason}"
