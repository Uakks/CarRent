from datetime import datetime
from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.cars.models import Brand, Car, City
from apps.categories.models import Category

from .caches import preference_summary_key, safe_cache_get
from .models import MatchingPreference
from .services import get_localized_field

MIN_CAR_YEAR = 1950
MAX_CAR_SEATS = 50


class MatchingPreferenceBaseSerializer(serializers.ModelSerializer):
    city_name = serializers.SerializerMethodField()
    category_name = serializers.SerializerMethodField()
    brand_name = serializers.CharField(
        source="brand.name", read_only=True, default=None
    )

    class Meta:
        model = MatchingPreference
        fields = (
            "id",
            "user",
            "name",
            "city",
            "city_name",
            "category",
            "category_name",
            "brand",
            "brand_name",
            "min_daily_price",
            "max_daily_price",
            "min_year",
            "min_seats",
            "transmission",
            "fuel_type",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "user", "created_at", "updated_at")

    def get_city_name(self, obj: MatchingPreference) -> str | None:
        return get_localized_field(obj.city, "name")

    def get_category_name(self, obj: MatchingPreference) -> str | None:
        return get_localized_field(obj.category, "name")


class MatchingPreferenceListSerializer(MatchingPreferenceBaseSerializer):
    cached_match_count = serializers.SerializerMethodField()

    class Meta(MatchingPreferenceBaseSerializer.Meta):
        fields = (
            "id",
            "name",
            "city",
            "city_name",
            "category",
            "category_name",
            "brand",
            "brand_name",
            "min_daily_price",
            "max_daily_price",
            "min_year",
            "min_seats",
            "transmission",
            "fuel_type",
            "cached_match_count",
            "updated_at",
        )

    def get_cached_match_count(self, obj: MatchingPreference) -> int | None:
        summary = safe_cache_get(preference_summary_key(obj.pk))
        return summary.get("matched_count") if isinstance(summary, dict) else None


class MatchingPreferenceDetailSerializer(MatchingPreferenceBaseSerializer):
    match_summary = serializers.SerializerMethodField()

    class Meta(MatchingPreferenceBaseSerializer.Meta):
        fields = MatchingPreferenceBaseSerializer.Meta.fields + ("match_summary",)

    def get_match_summary(self, obj: MatchingPreference) -> dict[str, Any] | None:
        return safe_cache_get(preference_summary_key(obj.pk))


class MatchingPreferenceListFiltersSerializer(serializers.Serializer):
    name = serializers.CharField(required=False, max_length=100)


class MatchingPreferenceWriteMixin:
    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError(_("Preference name cannot be blank."))
        return cleaned

    def validate_min_year(self, value: int | None) -> int | None:
        if value is None:
            return value
        max_year = datetime.now().year + 1
        if value < MIN_CAR_YEAR or value > max_year:
            raise serializers.ValidationError(
                _("Minimum year must be between %(min)s and %(max)s.")
                % {"min": MIN_CAR_YEAR, "max": max_year}
            )
        return value

    def validate_min_seats(self, value: int | None) -> int | None:
        if value is None:
            return value
        if value < 1 or value > MAX_CAR_SEATS:
            raise serializers.ValidationError(
                _("Minimum seats must be between 1 and %(max)s.")
                % {"max": MAX_CAR_SEATS}
            )
        return value

    def validate_transmission(self, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    def validate_fuel_type(self, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        instance = getattr(self, "instance", None)
        min_price = attrs.get(
            "min_daily_price",
            instance.min_daily_price if instance is not None else None,
        )
        max_price = attrs.get(
            "max_daily_price",
            instance.max_daily_price if instance is not None else None,
        )
        if min_price is not None and max_price is not None and min_price > max_price:
            raise serializers.ValidationError(
                {
                    "max_daily_price": _(
                        "Maximum daily price must be greater than or equal to "
                        "minimum daily price."
                    )
                }
            )

        request = self.context.get("request")
        user = instance.user if instance is not None else getattr(request, "user", None)
        name = attrs.get("name", instance.name if instance is not None else None)
        if user is not None and user.is_authenticated and name:
            dup_qs = MatchingPreference.objects.filter(user=user, name=name)
            if instance is not None:
                dup_qs = dup_qs.exclude(pk=instance.pk)
            if dup_qs.exists():
                raise serializers.ValidationError(
                    {
                        "name": _(
                            "You already have a matching preference with this name."
                        )
                    }
                )

        return attrs


class MatchingPreferenceCreateSerializer(
    MatchingPreferenceWriteMixin, serializers.ModelSerializer
):
    city = serializers.PrimaryKeyRelatedField(
        queryset=City.objects.filter(deleted_at__isnull=True),
        required=False,
        allow_null=True,
    )
    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.filter(deleted_at__isnull=True),
        required=False,
        allow_null=True,
    )
    brand = serializers.PrimaryKeyRelatedField(
        queryset=Brand.objects.filter(deleted_at__isnull=True),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = MatchingPreference
        fields = (
            "name",
            "city",
            "category",
            "brand",
            "min_daily_price",
            "max_daily_price",
            "min_year",
            "min_seats",
            "transmission",
            "fuel_type",
        )


class MatchingPreferenceUpdateSerializer(MatchingPreferenceCreateSerializer):
    class Meta(MatchingPreferenceCreateSerializer.Meta):
        extra_kwargs = {"name": {"required": False}}


class MatchingDateRangeQuerySerializer(serializers.Serializer):
    starts_at = serializers.DateTimeField(required=False, allow_null=True)
    ends_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        starts_at = attrs.get("starts_at")
        ends_at = attrs.get("ends_at")
        if bool(starts_at) != bool(ends_at):
            raise serializers.ValidationError(
                _("Both starts_at and ends_at must be provided together.")
            )
        if starts_at is not None and ends_at is not None and ends_at <= starts_at:
            raise serializers.ValidationError(
                {"ends_at": _("End date must be after start date.")}
            )
        return attrs


class MatchingSearchQuerySerializer(MatchingDateRangeQuerySerializer):
    city = serializers.UUIDField(required=False, allow_null=True)
    category = serializers.UUIDField(required=False, allow_null=True)
    brand = serializers.UUIDField(required=False, allow_null=True)
    min_daily_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    max_daily_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    min_year = serializers.IntegerField(
        min_value=MIN_CAR_YEAR, required=False, allow_null=True
    )
    min_seats = serializers.IntegerField(
        min_value=1, max_value=MAX_CAR_SEATS, required=False, allow_null=True
    )
    transmission = serializers.CharField(
        max_length=20, required=False, allow_blank=True
    )
    fuel_type = serializers.CharField(max_length=20, required=False, allow_blank=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        min_price = attrs.get("min_daily_price")
        max_price = attrs.get("max_daily_price")
        if min_price is not None and max_price is not None and min_price > max_price:
            raise serializers.ValidationError(
                {
                    "max_daily_price": _(
                        "Maximum daily price must be greater than or equal to "
                        "minimum daily price."
                    )
                }
            )
        return attrs


class MatchedCarSerializer(serializers.ModelSerializer):
    brand_name = serializers.CharField(source="model.brand.name", read_only=True)
    model_name = serializers.CharField(source="model.name", read_only=True)
    city_name = serializers.SerializerMethodField()
    category_name = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()

    class Meta:
        model = Car
        fields = (
            "car_id",
            "brand_name",
            "model_name",
            "city",
            "city_name",
            "category",
            "category_name",
            "year",
            "color",
            "transmission",
            "fuel_type",
            "seats",
            "mileage_km",
            "price_per_day",
            "currency",
            "pickup_address",
            "description",
            "status",
        )

    def get_city_name(self, obj: Car) -> str | None:
        return get_localized_field(obj.city, "name")

    def get_category_name(self, obj: Car) -> str | None:
        return get_localized_field(obj.category, "name")

    def get_description(self, obj: Car) -> str | None:
        return get_localized_field(obj, "description")
