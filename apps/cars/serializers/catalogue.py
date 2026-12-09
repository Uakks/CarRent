# Python modules
from typing import (
    Any,
    Optional,
)

# Django modules
from django.db.models import (
    Model,
    QuerySet,
)
from django.utils.translation import gettext as _

# Django REST Framework
from rest_framework.serializers import (
    CharField,
    ModelSerializer,
    PrimaryKeyRelatedField,
    Serializer,
    SerializerMethodField,
    UUIDField,
    ValidationError,
)

# Project modules
from apps.abstracts.localization import localized_value
from apps.cars.models import (
    Brand,
    CarModel,
    City,
)


def validate_unique_name(
    queryset: QuerySet,
    instance: Optional[Model],
    message: str,
    **lookups: Any,
) -> None:
    """
    Raise ValidationError if a not deleted object with the lookups already exists.

    Parameters:
        queryset: QuerySet
            Objects to search in.
        instance: Optional[Model]
            Updated object (excluded from the search).
        message: str
            Error message.
        **lookups: dict
            Field lookups, e.g. name__iexact="Toyota".
    """
    duplicates: QuerySet = queryset.filter(
        deleted_at__isnull=True,
        **lookups,
    )
    if instance is not None:
        duplicates = duplicates.exclude(pk=instance.pk)
    if duplicates.exists():
        raise ValidationError(message)


# ----------------------------------------------
# Brand
#
class BrandBaseSerializer(ModelSerializer):
    """
    Base serializer for Brand instances.
    """

    class Meta:
        """
        Customize the serializer's metadata.
        """
        model = Brand
        fields = "__all__"


class BrandListSerializer(BrandBaseSerializer):
    """
    Serializer for listing Brand instances.
    """

    class Meta(BrandBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "id",
            "name",
        )


class BrandCreateSerializer(BrandBaseSerializer):
    """
    Serializer for creating and updating Brand instances (staff only).
    """

    class Meta(BrandBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "id",
            "name",
        )
        read_only_fields = (
            "id",
        )

    def validate_name(self, value: str) -> str:
        """Validates that the brand name is unique (case insensitive)."""
        name: str = value.strip()
        validate_unique_name(
            queryset=Brand.objects.all(),
            instance=self.instance,
            message=_("A brand with this name already exists."),
            name__iexact=name,
        )
        return name


# ----------------------------------------------
# Car model
#
class CarModelBaseSerializer(ModelSerializer):
    """
    Base serializer for CarModel instances.
    """

    class Meta:
        """
        Customize the serializer's metadata.
        """
        model = CarModel
        fields = "__all__"


class CarModelListSerializer(CarModelBaseSerializer):
    """
    Serializer for listing CarModel instances.
    """

    brand_name = CharField(
        source="brand.name",
        read_only=True,
    )

    class Meta(CarModelBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "id",
            "brand",
            "brand_name",
            "name",
        )


class CarModelCreateSerializer(CarModelBaseSerializer):
    """
    Serializer for creating and updating CarModel instances (staff only).
    """

    brand = PrimaryKeyRelatedField(
        queryset=Brand.objects.filter(deleted_at__isnull=True),
    )

    class Meta(CarModelBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "id",
            "brand",
            "name",
        )
        read_only_fields = (
            "id",
        )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Validates that the model name is unique within the brand."""
        brand: Brand = attrs.get("brand", getattr(self.instance, "brand", None))
        name: str = attrs.get("name", getattr(self.instance, "name", "")).strip()
        try:
            validate_unique_name(
                queryset=CarModel.objects.filter(brand=brand),
                instance=self.instance,
                message=_("This brand already has a model with this name."),
                name__iexact=name,
            )
        except ValidationError as exc:
            raise ValidationError(detail={"name": exc.detail}) from exc
        if "name" in attrs:
            attrs["name"] = name
        return attrs


class CarModelFiltersSerializer(Serializer):
    """
    Serializer for validating query parameters of the car models list.
    """

    brand = UUIDField(required=False)
    search = CharField(
        max_length=100,
        required=False,
    )


# ----------------------------------------------
# City
#
class CityBaseSerializer(ModelSerializer):
    """
    Base serializer for City instances.
    """

    class Meta:
        """
        Customize the serializer's metadata.
        """
        model = City
        fields = "__all__"


class CityListSerializer(CityBaseSerializer):
    """
    Serializer for listing City instances. "name" is in the request language.
    """

    name = SerializerMethodField(
        method_name="get_name",
    )

    class Meta(CityBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "id",
            "slug",
            "name",
            "name_en",
            "name_ru",
            "name_kk",
        )

    def get_name(self, obj: City) -> Optional[str]:
        """
        Get city name in the current language.

        Parameters:
            obj: City
                The City instance.

        Returns:
            Optional[str]
                Localized city name.
        """
        return localized_value(obj, "name")


class CityCreateSerializer(CityBaseSerializer):
    """
    Serializer for creating and updating City instances (staff only).
    """

    class Meta(CityBaseSerializer.Meta):
        """
        Customize the serializer's metadata.
        """
        fields = (
            "id",
            "slug",
            "name_en",
            "name_ru",
            "name_kk",
        )
        read_only_fields = (
            "id",
        )


class CatalogueFiltersSerializer(Serializer):
    """
    Serializer for validating the search query parameter of catalogue lists.
    """

    search = CharField(
        max_length=100,
        required=False,
    )
