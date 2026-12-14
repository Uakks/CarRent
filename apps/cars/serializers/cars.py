# Python modules
from datetime import datetime
from typing import (
    Any,
    Optional,
)

# Django modules
from django.utils import timezone
from django.utils.translation import gettext as _

# Django REST Framework
from rest_framework.serializers import (
    CharField,
    ChoiceField,
    DateTimeField,
    DecimalField,
    IntegerField,
    ModelSerializer,
    PrimaryKeyRelatedField,
    RegexField,
    Serializer,
    SerializerMethodField,
    UUIDField,
    ValidationError,
)

# Project modules
from apps.abstracts.localization import localized_value
from apps.cars.models import (
    Car,
    CarModel,
    City,
)
from apps.cars.permissions import may_manage_car
from apps.cars.services import has_open_orders
from apps.categories.models import Category


MIN_CAR_YEAR = 1950
MIN_SEATS = 1
MAX_SEATS = 60
PRIVATE_FIELDS = (
    "owner",
    "vin",
    "pickup_address",
)
ORDERING_CHOICES = (
    "price_per_day",
    "-price_per_day",
    "year",
    "-year",
    "created_at",
    "-created_at",
)


class CarBaseSerializer(ModelSerializer):
    """
    Base serializer for Car instances.
    """

    class Meta:
        """
        Customize the serializer's metadata.
        """
        model = Car
        fields = "__all__"


class CarListSerializer(CarBaseSerializer):
    """
    Serializer for listing Car instances (catalogue card).
    """

    brand_name = CharField(
        source="model.brand.name",
        read_only=True,
    )
    model_name = CharField(
        source="model.name",
        read_only=True,
    )
    category_name = SerializerMethodField(
        method_name="get_category_name",
    )
    city_name = SerializerMethodField(
        method_name="get_city_name",
    )
    transmission_label = CharField(
        source="get_transmission_display",
        read_only=True,
    )
    fuel_type_label = CharField(
        source="get_fuel_type_display",
        read_only=True,
    )
    status_label = CharField(
        source="get_status_display",
        read_only=True,
    )

    class Meta(CarBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "car_id",
            "brand_name",
            "model",
            "model_name",
            "category",
            "category_name",
            "city",
            "city_name",
            "year",
            "transmission",
            "transmission_label",
            "fuel_type",
            "fuel_type_label",
            "seats",
            "price_per_day",
            "currency",
            "status",
            "status_label",
        )

    def get_category_name(self, obj: Car) -> Optional[str]:
        """
        Get category name in the current language.

        Parameters:
            obj: Car
                The Car instance.

        Returns:
            Optional[str]
                Localized category name.
        """
        return localized_value(obj.category, "name")

    def get_city_name(self, obj: Car) -> Optional[str]:
        """
        Get city name in the current language.

        Parameters:
            obj: Car
                The Car instance.

        Returns:
            Optional[str]
                Localized city name.
        """
        return localized_value(obj.city, "name")


class CarDetailSerializer(CarListSerializer):
    """
    Serializer for displaying detail Car instances.
    Private fields (owner, vin, pickup_address) are visible only to the owner and staff.
    """

    description = SerializerMethodField(
        method_name="get_description",
    )

    class Meta(CarListSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = CarListSerializer.Meta.fields + (
            "owner",
            "vin",
            "color",
            "mileage_km",
            "pickup_address",
            "description",
            "description_en",
            "description_ru",
            "description_kk",
            "created_at",
            "updated_at",
        )

    def get_description(self, obj: Car) -> Optional[str]:
        """
        Get car description in the current language.

        Parameters:
            obj: Car
                The Car instance.

        Returns:
            Optional[str]
                Localized description.
        """
        return localized_value(obj, "description")

    def to_representation(self, instance: Car) -> dict[str, Any]:
        """Hide private fields from users who don't manage the car."""
        representation: dict[str, Any] = super().to_representation(instance)
        request: Any = self.context.get("request")
        user: Any = getattr(request, "user", None)
        if not may_manage_car(user=user, car=instance):
            field: str
            for field in PRIVATE_FIELDS:
                representation.pop(field, None)
        return representation


class CarCreateSerializer(CarBaseSerializer):
    """
    Serializer for creating Car instances. The owner is the current user.
    """

    category = PrimaryKeyRelatedField(
        queryset=Category.objects.filter(deleted_at__isnull=True),
    )
    model = PrimaryKeyRelatedField(
        queryset=CarModel.objects.filter(deleted_at__isnull=True),
    )
    city = PrimaryKeyRelatedField(
        queryset=City.objects.filter(deleted_at__isnull=True),
    )
    currency = RegexField(
        regex=r"\A[A-Za-z]{3}\Z",
    )
    price_per_day = DecimalField(
        max_digits=Car.PRICE_MAX_DIGITS,
        decimal_places=Car.PRICE_DECIMAL_PLACES,
        min_value=Car.PRICE_MIN_VALUE,
    )
    seats = IntegerField(
        min_value=MIN_SEATS,
        max_value=MAX_SEATS,
    )

    class Meta(CarBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "car_id",
            "category",
            "model",
            "city",
            "vin",
            "year",
            "color",
            "transmission",
            "fuel_type",
            "seats",
            "mileage_km",
            "price_per_day",
            "currency",
            "pickup_address",
            "description_en",
            "description_ru",
            "description_kk",
            "status",
        )
        read_only_fields = (
            "car_id",
        )

    def validate_year(self, value: int) -> int:
        """Validates the year field: from MIN_CAR_YEAR to the next year."""
        max_year: int = timezone.now().year + 1
        if not MIN_CAR_YEAR <= value <= max_year:
            raise ValidationError(
                _("Enter a year from %(min)s to %(max)s.") % {
                    "min": MIN_CAR_YEAR,
                    "max": max_year,
                }
            )
        return value

    def validate_currency(self, value: str) -> str:
        """Validates the currency field (ISO code in upper case)."""
        return value.upper()

    def validate_vin(self, value: Optional[str]) -> Optional[str]:
        """Validates the vin field. Empty VIN is stored as NULL."""
        return value.upper() if value else None

    def create(self, validated_data: dict[str, Any]) -> Car:
        """Create a car owned by the current user."""
        validated_data["owner"] = self.context["request"].user
        return super().create(validated_data)


class CarUpdateSerializer(CarCreateSerializer):
    """
    Serializer for updating Car instances.
    """

    class Meta(CarCreateSerializer.Meta):
        """
        Customize the serializer's metadata.
        """

    def validate_status(self, value: str) -> str:
        """A car with open rental orders cannot be deactivated."""
        if (
            self.instance is not None and
            value == Car.Status.INACTIVE and
            self.instance.status != Car.Status.INACTIVE and
            has_open_orders(self.instance)
        ):
            raise ValidationError(_("This car has an open rental order."))
        return value


class CarFiltersSerializer(Serializer):
    """
    Serializer for validating query parameters of the cars list.
    """

    category = UUIDField(required=False)
    city = UUIDField(required=False)
    brand = UUIDField(required=False)
    transmission = ChoiceField(
        choices=Car.Transmission.choices,
        required=False,
    )
    fuel_type = ChoiceField(
        choices=Car.FuelType.choices,
        required=False,
    )
    min_price = DecimalField(
        max_digits=Car.PRICE_MAX_DIGITS,
        decimal_places=Car.PRICE_DECIMAL_PLACES,
        min_value=Car.PRICE_MIN_VALUE,
        required=False,
    )
    max_price = DecimalField(
        max_digits=Car.PRICE_MAX_DIGITS,
        decimal_places=Car.PRICE_DECIMAL_PLACES,
        min_value=Car.PRICE_MIN_VALUE,
        required=False,
    )
    min_year = IntegerField(
        min_value=MIN_CAR_YEAR,
        required=False,
    )
    min_seats = IntegerField(
        min_value=MIN_SEATS,
        required=False,
    )
    search = CharField(
        max_length=100,
        required=False,
    )
    ordering = ChoiceField(
        choices=ORDERING_CHOICES,
        required=False,
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Validates that min_price does not exceed max_price."""
        min_price: Any = attrs.get("min_price")
        max_price: Any = attrs.get("max_price")
        if min_price is not None and max_price is not None and min_price > max_price:
            raise ValidationError(
                detail={
                    "max_price": [_("Enter a maximum at least as high as the minimum.")]
                }
            )
        return attrs


class OwnedCarFiltersSerializer(Serializer):
    status = ChoiceField(choices=Car.Status.choices, required=False)


class AvailabilityWindowSerializer(Serializer):
    """
    Serializer for validating availability period query parameters.
    """

    starts_at = DateTimeField()
    ends_at = DateTimeField()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Validates that the period ends after it starts."""
        starts_at: datetime = attrs["starts_at"]
        ends_at: datetime = attrs["ends_at"]
        if ends_at <= starts_at:
            raise ValidationError(
                detail={
                    "ends_at": [_("The end time must be after the start time.")]
                }
            )
        return attrs


class AvailableCarsFiltersSerializer(AvailabilityWindowSerializer, CarFiltersSerializer):
    """
    Serializer for validating query parameters of available cars search:
    period (starts_at, ends_at) plus the usual cars list filters.
    """

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Validates both the filters and the period."""
        attrs = CarFiltersSerializer.validate(self, attrs)
        return AvailabilityWindowSerializer.validate(self, attrs)
