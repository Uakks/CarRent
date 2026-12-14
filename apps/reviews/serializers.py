from typing import Any

from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.abstracts.localization import localized_value, request_language
from apps.abstracts.models import Language
from apps.orders.models import RentalOrder

from .models import Review


class ReviewListSerializer(serializers.ModelSerializer):
    car = serializers.UUIDField(source="order.car_id", read_only=True)
    author = serializers.SerializerMethodField()
    text = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = (
            "id",
            "order",
            "car",
            "author",
            "rating",
            "text",
            "original_language",
            "created_at",
        )
        read_only_fields = fields

    def get_author(self, obj: Review) -> str:
        return obj.order.renter.first_name or _("CarRent user")

    def get_text(self, obj: Review) -> str | None:
        return localized_value(obj, "comment")


class ReviewWriteSerializer(serializers.Serializer):
    order = serializers.PrimaryKeyRelatedField(
        queryset=RentalOrder.objects.filter(deleted_at__isnull=True),
        pk_field=serializers.UUIDField(),
    )
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    language = serializers.ChoiceField(choices=Language.choices, required=False)

    def get_fields(self) -> dict[str, serializers.Field]:
        fields = super().get_fields()
        if self.instance is not None:
            fields.pop("order")
        return fields

    def validate_order(self, order: RentalOrder) -> RentalOrder:
        if order.renter_id != self.context["request"].user.pk:
            raise serializers.ValidationError(_("You can only review your own orders."))
        if order.status != RentalOrder.Status.COMPLETED:
            raise serializers.ValidationError(
                _("Only completed orders can be reviewed.")
            )
        if Review._base_manager.filter(order=order).exists():
            raise serializers.ValidationError(
                _("This order has already been reviewed.")
            )
        return order

    def create(self, data: dict[str, Any]) -> Review:
        review = Review(order=data["order"], rating=data["rating"])
        review.set_comment(
            data.get("comment"),
            data.get("language") or request_language(self.context["request"]),
        )
        try:
            with transaction.atomic():
                review.save()
        except IntegrityError:
            raise serializers.ValidationError(
                {"order": [_("This order has already been reviewed.")]}
            )
        return review

    def update(self, review: Review, data: dict[str, Any]) -> Review:
        review.rating = data.get("rating", review.rating)
        if "comment" in data or "language" in data:
            original = getattr(review, f"comment_{review.original_language}")
            review.set_comment(
                data.get("comment", original),
                data.get("language", review.original_language),
            )
        review.save()
        return review


class ReviewFilterSerializer(serializers.Serializer):
    car = serializers.UUIDField(required=False)
    order = serializers.UUIDField(required=False)
    rating = serializers.RegexField(r"^[1-5](,[1-5])*$", required=False)
