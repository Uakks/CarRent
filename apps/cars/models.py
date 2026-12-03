import uuid

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models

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
    car_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cars",
    )
    category = models.ForeignKey(
        "categories.Category",
        on_delete=models.PROTECT,
        related_name="cars",
    )
    model = models.ForeignKey(CarModel, on_delete=models.PROTECT, related_name="cars")
    city = models.ForeignKey(City, on_delete=models.PROTECT, related_name="cars")
    vin = models.CharField(max_length=17, unique=True, null=True, blank=True)
    year = models.PositiveSmallIntegerField()
    color = models.CharField(max_length=50)
    transmission = models.CharField(max_length=20)
    fuel_type = models.CharField(max_length=20)
    seats = models.PositiveSmallIntegerField()
    mileage_km = models.PositiveIntegerField()
    price_per_day = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    pickup_address = models.TextField()
    description_en = models.TextField(null=True, blank=True)
    description_ru = models.TextField(null=True, blank=True)
    description_kk = models.TextField(null=True, blank=True)
    status = models.CharField(max_length=20, default="active")

    def __str__(self):
        return f"{self.year} {self.model}"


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
