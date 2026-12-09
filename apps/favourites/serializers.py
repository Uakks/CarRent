# Python modules
from typing import Any

# Django modules
from django.utils.translation import gettext as _

# Django REST Framework
from rest_framework.serializers import (
    ModelSerializer,
    PrimaryKeyRelatedField,
    Serializer,
    ValidationError,
)

# Project modules
from apps.cars.models import Car
from apps.cars.serializers.cars import CarListSerializer
from apps.favourites.models import Favourite


class FavouriteBaseSerializer(ModelSerializer):
    """
    Base serializer for Favourite instances.
    """

    class Meta:
        """
        Customize the serializer's metadata.
        """
        model = Favourite
        fields = "__all__"


class FavouriteListSerializer(FavouriteBaseSerializer):
    """
    Serializer for listing Favourite instances with the car card.
    """

    car = CarListSerializer(read_only=True)

    class Meta(FavouriteBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "id",
            "car",
            "availability_snapshot",
            "availability_checked_at",
            "created_at",
        )


class FavouriteCarSerializer(Serializer):
    """
    Serializer for validating the car of a favourite (create and toggle).
    Only listed (active and not deleted) cars can be added.
    """

    car = PrimaryKeyRelatedField(
        queryset=Car.objects.filter(
            status=Car.Status.ACTIVE,
            deleted_at__isnull=True,
        ),
    )


class FavouriteCreateSerializer(FavouriteCarSerializer):
    """
    Serializer for creating Favourite instances for the current user.
    A previously deleted favourite of the same car is restored.
    """

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Validates that the car is not in the user's favourites yet."""
        user: Any = self.context["request"].user
        car: Car = attrs["car"]
        if Favourite.objects.filter(user=user, car=car, deleted_at__isnull=True).exists():
            raise ValidationError(
                detail={
                    "car": [_("This car is already a favourite.")]
                }
            )
        return attrs

    def create(self, validated_data: dict[str, Any]) -> Favourite:
        """Create a favourite or restore the deleted one."""
        user: Any = self.context["request"].user
        car: Car = validated_data["car"]

        deleted_favourite: Favourite | None = Favourite.objects.filter(
            user=user,
            car=car,
            deleted_at__isnull=False,
        ).order_by("-deleted_at").first()

        if deleted_favourite is None:
            return Favourite.objects.create(user=user, car=car)

        deleted_favourite.deleted_at = None
        deleted_favourite.availability_snapshot = None
        deleted_favourite.availability_checked_at = None
        deleted_favourite.save(
            update_fields=[
                "deleted_at",
                "availability_snapshot",
                "availability_checked_at",
                "updated_at",
            ]
        )
        return deleted_favourite
