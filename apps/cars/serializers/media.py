# Python modules
from datetime import datetime
from typing import Any

# Django modules
from django.utils.translation import gettext as _

# Django REST Framework
from rest_framework.serializers import (
    ModelSerializer,
    PrimaryKeyRelatedField,
    Serializer,
    UUIDField,
    ValidationError,
)

# Project modules
from apps.cars.models import (
    AvailabilityBlock,
    Car,
    CarPhoto,
)


# ----------------------------------------------
# Car photo
#
class CarPhotoBaseSerializer(ModelSerializer):
    """
    Base serializer for CarPhoto instances.
    """

    class Meta:
        """
        Customize the serializer's metadata.
        """
        model = CarPhoto
        fields = "__all__"


class CarPhotoListSerializer(CarPhotoBaseSerializer):
    """
    Serializer for listing CarPhoto instances.
    """

    class Meta(CarPhotoBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "id",
            "car",
            "image",
            "position",
            "created_at",
        )


class CarPhotoCreateSerializer(CarPhotoBaseSerializer):
    """
    Serializer for uploading CarPhoto instances (multipart/form-data).
    """

    car = PrimaryKeyRelatedField(
        queryset=Car.objects.filter(deleted_at__isnull=True),
    )

    class Meta(CarPhotoBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "id",
            "car",
            "image",
            "position",
        )
        read_only_fields = (
            "id",
        )
        # Position uniqueness is checked in the view with the car locked
        validators = []


class CarPhotoUpdateSerializer(CarPhotoBaseSerializer):
    """
    Serializer for changing the position of a CarPhoto. The car can't be changed.
    """

    class Meta(CarPhotoBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "id",
            "car",
            "image",
            "position",
        )
        read_only_fields = (
            "id",
            "car",
            "image",
        )
        validators = []


# ----------------------------------------------
# Availability block
#
class AvailabilityBlockBaseSerializer(ModelSerializer):
    """
    Base serializer for AvailabilityBlock instances.
    """

    class Meta:
        """
        Customize the serializer's metadata.
        """
        model = AvailabilityBlock
        fields = "__all__"


class AvailabilityBlockListSerializer(AvailabilityBlockBaseSerializer):
    """
    Serializer for listing AvailabilityBlock instances.
    """

    class Meta(AvailabilityBlockBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "id",
            "car",
            "starts_at",
            "ends_at",
            "reason",
            "created_at",
        )


class AvailabilityBlockCreateSerializer(AvailabilityBlockBaseSerializer):
    """
    Serializer for creating AvailabilityBlock instances.
    """

    car = PrimaryKeyRelatedField(
        queryset=Car.objects.filter(deleted_at__isnull=True),
    )

    class Meta(AvailabilityBlockBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "id",
            "car",
            "starts_at",
            "ends_at",
            "reason",
        )
        read_only_fields = (
            "id",
        )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Validates that the block ends after it starts."""
        starts_at: datetime = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends_at: datetime = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if starts_at and ends_at and ends_at <= starts_at:
            raise ValidationError(
                detail={
                    "ends_at": [_("The end time must be after the start time.")]
                }
            )
        return attrs


class AvailabilityBlockUpdateSerializer(AvailabilityBlockCreateSerializer):
    """
    Serializer for updating AvailabilityBlock instances. The car can't be changed.
    """

    car = PrimaryKeyRelatedField(read_only=True)

    class Meta(AvailabilityBlockCreateSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        read_only_fields = (
            "id",
            "car",
        )


class CarRecordFiltersSerializer(Serializer):
    """
    Serializer for validating the ?car= query parameter of photos and blocks lists.
    """

    car = UUIDField(required=False)


class CarPhotosFiltersSerializer(Serializer):
    """
    Serializer for validating query parameters of the public photos list (car is required).
    """

    car = UUIDField()
