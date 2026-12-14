from collections.abc import Mapping
from decimal import Decimal
from typing import Any, Optional

from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext
from rest_framework import serializers

from apps.orders.models import RentalOrder
from apps.payments.models import Payment, Refund


class PaymentFilterSerializer(serializers.Serializer):
    order = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(choices=Payment.Status.choices, required=False)


class RefundFilterSerializer(serializers.Serializer):
    payment = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(choices=Refund.Status.choices, required=False)


def validate_payment_terms(order: RentalOrder, amount: Decimal, currency: str) -> None:
    if amount != order.total_amount:
        raise serializers.ValidationError(
            {"amount": gettext("The amount must match the order total.")}
        )
    if currency.upper() != order.currency.upper():
        raise serializers.ValidationError(
            {"currency": gettext("The currency must match the order currency.")}
        )


class RefundBaseSerializer(serializers.ModelSerializer):
    """Base serializer for Refund model."""

    class Meta:
        model = Refund
        fields = "__all__"


class RefundListSerializer(RefundBaseSerializer):
    """Serializer for listing Refund instances."""

    class Meta(RefundBaseSerializer.Meta):
        fields = (
            "id",
            "payment",
            "amount",
            "reason",
            "status",
            "created_at",
        )


class RefundDetailSerializer(RefundBaseSerializer):
    """Serializer for displaying Refund details."""

    class Meta(RefundBaseSerializer.Meta):
        fields = (
            "id",
            "payment",
            "amount",
            "provider_refund_id",
            "idempotency_key",
            "reason",
            "status",
            "created_at",
            "updated_at",
        )


class RefundCreateSerializer(RefundBaseSerializer):
    """Serializer for creating a Refund with ownership and amount checks."""

    class Meta(RefundBaseSerializer.Meta):
        fields = (
            "payment",
            "amount",
            "provider_refund_id",
            "reason",
        )

    payment = serializers.PrimaryKeyRelatedField(
        queryset=Payment.objects.select_related("order").select_for_update(
            of=("self",)
        ),
        pk_field=serializers.UUIDField(),
    )

    def validate_provider_refund_id(self, value: Optional[str]) -> Optional[str]:
        return value or None

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        request = self.context["request"]
        payment: Payment = attrs["payment"]
        amount: Decimal = attrs["amount"]

        if payment.deleted_at is not None:
            raise serializers.ValidationError(
                {"payment": [gettext("Payment was not found.")]}
            )

        if not (request.user.is_staff or request.user.is_superuser):
            if payment.order.renter_id != request.user.pk:
                raise serializers.ValidationError(
                    {
                        "payment": [
                            gettext(
                                "You can only request refunds for your own payments."
                            )
                        ]
                    }
                )

        if payment.status != Payment.Status.PAID:
            raise serializers.ValidationError(
                {"payment": [gettext("Only a paid payment can be refunded.")]}
            )

        already_refunded: Decimal = payment.refunds.filter(
            deleted_at__isnull=True,
            status__in=(Refund.Status.PENDING, Refund.Status.SUCCEEDED),
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        if already_refunded + amount > payment.amount:
            raise serializers.ValidationError(
                {
                    "amount": [
                        gettext(
                            "Refund amount exceeds the remaining refundable balance."
                        )
                    ]
                }
            )

        return attrs


class PaymentBaseSerializer(serializers.ModelSerializer):
    """Base serializer for Payment model."""

    class Meta:
        model = Payment
        fields = "__all__"


class PaymentListSerializer(PaymentBaseSerializer):
    """Serializer for listing Payment instances."""

    payment_id = serializers.UUIDField(read_only=True)
    total_price = serializers.DecimalField(
        source="amount", max_digits=12, decimal_places=2, read_only=True
    )
    is_paid = serializers.BooleanField(read_only=True)

    class Meta(PaymentBaseSerializer.Meta):
        fields = (
            "id",
            "payment_id",
            "order",
            "amount",
            "total_price",
            "currency",
            "provider",
            "status",
            "is_paid",
            "paid_at",
            "created_at",
        )


class PaymentDetailSerializer(PaymentListSerializer):
    """Detailed Payment serializer with nested refunds."""

    refunds = RefundListSerializer(many=True, read_only=True)

    class Meta(PaymentListSerializer.Meta):
        fields = PaymentListSerializer.Meta.fields + (
            "start_datetime",
            "provider_payment_id",
            "idempotency_key",
            "refunds",
            "updated_at",
        )


class PaymentCreateSerializer(PaymentBaseSerializer):
    """Serializer for creating a Payment with owner validation."""

    class Meta(PaymentBaseSerializer.Meta):
        fields = (
            "order",
            "amount",
            "currency",
            "provider",
            "provider_payment_id",
            "start_datetime",
        )
        extra_kwargs = {
            "order": {"pk_field": serializers.UUIDField()},
            "currency": {"required": False},
            "provider": {"required": False},
            "start_datetime": {"required": False},
        }

    def to_internal_value(self, data: Any) -> dict[str, Any]:
        if isinstance(data, Mapping) and "total_price" in data and "amount" not in data:
            data = data.copy()
            data["amount"] = data["total_price"]
        return super().to_internal_value(data)

    def validate_provider_payment_id(self, value: Optional[str]) -> Optional[str]:
        return value or None

    def validate_order(self, order: RentalOrder) -> RentalOrder:
        request = self.context["request"]
        if order.deleted_at is not None:
            raise serializers.ValidationError(gettext("Order was not found."))
        if not (request.user.is_staff or request.user.is_superuser):
            if order.renter_id != request.user.pk:
                raise serializers.ValidationError(
                    gettext("You can only create payments for your own orders.")
                )
        if order.status != RentalOrder.Status.PENDING or (
            order.hold_expires_at is not None
            and order.hold_expires_at <= timezone.now()
        ):
            raise serializers.ValidationError(
                gettext("This order can no longer be paid.")
            )
        return order

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        order = attrs["order"]
        validate_payment_terms(
            order, attrs["amount"], attrs.get("currency", order.currency)
        )
        return attrs

    def create(self, validated_data: dict[str, Any]) -> Payment:
        order: RentalOrder = validated_data["order"]
        validated_data.setdefault("currency", order.currency)
        validated_data.setdefault("start_datetime", order.starts_at)
        return super().create(validated_data)
