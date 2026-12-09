# Python modules
import uuid
from decimal import Decimal

# Django modules
from django.conf import settings
from django.core.validators import (
    FileExtensionValidator,
    MinValueValidator,
)
from django.db.models import (
    CharField,
    CheckConstraint,
    DateTimeField,
    DecimalField,
    F,
    FileField,
    ForeignKey,
    Index,
    PositiveIntegerField,
    PositiveSmallIntegerField,
    Q,
    SlugField,
    TextChoices,
    TextField,
    UniqueConstraint,
    UUIDField,
    CASCADE,
    PROTECT,
)
from django.utils.translation import gettext_lazy as _

# Project modules
from apps.abstracts.models import TimestampedModel, UUIDModel


class Brand(UUIDModel):
    """
    Brand database (table) model (Toyota, Hyundai, ...).
    """

    NAME_MAX_LEN = 100

    name = CharField(
        max_length=NAME_MAX_LEN,
    )

    class Meta:
        """Customization of the model's meta data."""

        ordering = ("name",)
        constraints = [
            UniqueConstraint(
                fields=("name",),
                condition=Q(deleted_at__isnull=True),
                name="cars_unique_brand_name",
            ),
        ]

    def __str__(self) -> str:
        """Returns the string representation of the object."""
        return self.name


class CarModel(UUIDModel):
    """
    Car model database (table) model (Camry, Tucson, ...).
    """

    NAME_MAX_LEN = 100

    brand = ForeignKey(
        to=Brand,
        on_delete=PROTECT,
        related_name="car_models",
    )
    name = CharField(
        max_length=NAME_MAX_LEN,
    )

    class Meta:
        """Customization of the model's meta data."""

        ordering = ("brand__name", "name")
        constraints = [
            UniqueConstraint(
                fields=("brand", "name"),
                condition=Q(deleted_at__isnull=True),
                name="cars_unique_model_name_per_brand",
            ),
        ]

    def __str__(self) -> str:
        """Returns the string representation of the object."""
        return f"{self.brand} {self.name}"


class City(UUIDModel):
    """
    City database (table) model with localized names.
    """

    SLUG_MAX_LEN = 100
    NAME_MAX_LEN = 100

    slug = SlugField(
        max_length=SLUG_MAX_LEN,
        unique=True,
    )
    name_en = CharField(
        max_length=NAME_MAX_LEN,
    )
    name_ru = CharField(
        max_length=NAME_MAX_LEN,
    )
    name_kk = CharField(
        max_length=NAME_MAX_LEN,
    )

    class Meta:
        """Customization of the model's meta data."""

        ordering = ("name_en",)
        verbose_name_plural = "cities"

    def __str__(self) -> str:
        """Returns the string representation of the object."""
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
    """
    Car photo database (table) model. Photos are ordered by position.
    """

    IMAGE_MAX_LEN = 255
    IMAGE_UPLOAD_TO = "cars/photos/"
    ALLOWED_EXTENSIONS = (
        "avif",
        "gif",
        "jpeg",
        "jpg",
        "png",
        "webp",
    )

    car = ForeignKey(
        to=Car,
        on_delete=CASCADE,
        related_name="photos",
    )
    image = FileField(
        upload_to=IMAGE_UPLOAD_TO,
        max_length=IMAGE_MAX_LEN,
        validators=[
            FileExtensionValidator(
                allowed_extensions=ALLOWED_EXTENSIONS,
            ),
        ],
    )
    position = PositiveSmallIntegerField()

    class Meta:
        """Customization of the model's meta data."""

        ordering = ("position",)
        constraints = [
            UniqueConstraint(
                fields=("car", "position"),
                condition=Q(deleted_at__isnull=True),
                name="cars_unique_photo_position_per_car",
            ),
        ]

    def __str__(self) -> str:
        """Returns the string representation of the object."""
        return f"{self.car} photo {self.position}"


class AvailabilityBlock(UUIDModel):
    """
    Availability block database (table) model.
    A period when the owner doesn't rent the car (repair, personal use, ...).
    """

    REASON_MAX_LEN = 30

    car = ForeignKey(
        to=Car,
        on_delete=CASCADE,
        related_name="availability_blocks",
    )
    starts_at = DateTimeField()
    ends_at = DateTimeField()
    reason = CharField(
        max_length=REASON_MAX_LEN,
    )

    class Meta:
        """Customization of the model's meta data."""

        ordering = ("starts_at",)
        constraints = [
            CheckConstraint(
                condition=Q(ends_at__gt=F("starts_at")),
                name="cars_availability_end_after_start",
                violation_error_message="The end time must be after the start time.",
            ),
        ]
        indexes = [
            Index(
                fields=("car", "starts_at", "ends_at"),
                name="cars_block_car_period_idx",
            ),
        ]

    def __str__(self) -> str:
        """Returns the string representation of the object."""
        return f"{self.car} - {self.reason}"
