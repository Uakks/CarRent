import math
from datetime import timedelta
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _, ngettext
from rest_framework import serializers

from apps.cars.models import AvailabilityBlock, Car

from .models import RentalOrder
from .services import blocking_orders

HOLD_DURATION = timedelta(minutes=15)
MAX_DAYS = 90


class RentalOrderListSerializer(serializers.ModelSerializer):
    car_title = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = RentalOrder
        fields = (
            "id",
            "car",
            "car_title",
            "starts_at",
            "ends_at",
            "billable_days",
            "total_amount",
            "currency",
            "status",
            "status_display",
            "hold_expires_at",
            "created_at",
        )
        read_only_fields = fields

    def get_car_title(self, obj: RentalOrder) -> str:
        return str(obj.car)


class RentalOrderDetailSerializer(RentalOrderListSerializer):
    review_id = serializers.SerializerMethodField()

    class Meta(RentalOrderListSerializer.Meta):
        fields = RentalOrderListSerializer.Meta.fields + (
            "renter",
            "price_per_day",
            "pickup_location",
            "review_id",
            "updated_at",
        )
        read_only_fields = fields

    def get_review_id(self, obj: RentalOrder) -> str | None:
        review = getattr(obj, "review", None)
        return str(review.pk) if review and review.deleted_at is None else None


class RentalOrderCreateSerializer(serializers.Serializer):
    car = serializers.PrimaryKeyRelatedField(
        queryset=Car.objects.filter(deleted_at__isnull=True, status="active"),
        pk_field=serializers.UUIDField(),
    )
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()
    pickup_location = serializers.CharField(
        required=False, allow_blank=True, max_length=500
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        starts_at, ends_at = attrs["starts_at"], attrs["ends_at"]
        if ends_at <= starts_at:
            raise serializers.ValidationError(
                {"ends_at": _("The end time must be after the start time.")}
            )
        if starts_at < timezone.now() - timedelta(minutes=5):
            raise serializers.ValidationError(
                {"starts_at": _("The rental cannot start in the past.")}
            )
        if ends_at - starts_at > timedelta(days=MAX_DAYS):
            raise serializers.ValidationError(
                {
                    "ends_at": ngettext(
                        "A rental cannot be longer than %(days)d day.",
                        "A rental cannot be longer than %(days)d days.",
                        MAX_DAYS,
                    )
                    % {"days": MAX_DAYS}
                }
            )
        if attrs["car"].owner_id == self.context["request"].user.pk:
            raise serializers.ValidationError(
                {"car": _("You cannot rent your own car.")}
            )
        return attrs

    @transaction.atomic
    def create(self, data: dict[str, Any]) -> RentalOrder:
        car = Car.objects.select_for_update().get(pk=data["car"].pk)
        starts_at, ends_at = data["starts_at"], data["ends_at"]
        blocked = AvailabilityBlock.objects.filter(
            car=car,
            deleted_at__isnull=True,
            starts_at__lt=ends_at,
            ends_at__gt=starts_at,
        )
        if blocking_orders(car.pk, starts_at, ends_at).exists() or blocked.exists():
            raise serializers.ValidationError(
                _("The car is not available for the selected dates.")
            )

        days = math.ceil((ends_at - starts_at) / timedelta(days=1))
        return RentalOrder.objects.create(
            renter=self.context["request"].user,
            car=car,
            starts_at=starts_at,
            ends_at=ends_at,
            billable_days=days,
            price_per_day=car.price_per_day,
            total_amount=car.price_per_day * days,
            currency=car.currency,
            pickup_location=data.get("pickup_location") or car.pickup_address,
            hold_expires_at=timezone.now() + HOLD_DURATION,
        )


class RentalOrderFilterSerializer(serializers.Serializer):
    status = serializers.CharField(required=False)
    role = serializers.ChoiceField(choices=("renter", "owner"), required=False)
    car = serializers.UUIDField(required=False)

    def validate_status(self, value: str) -> set[str]:
        statuses = {s.strip() for s in value.split(",") if s.strip()}
        if not statuses or not statuses <= set(RentalOrder.Status.values):
            raise serializers.ValidationError(_("Unknown status."))
        return statuses
