from collections.abc import Mapping

from rest_framework import serializers

from .models import Payment


class PaymentSerializer(serializers.ModelSerializer):
    payment_id = serializers.UUIDField(read_only=True)
    total_price = serializers.DecimalField(
        source="amount", max_digits=12, decimal_places=2, read_only=True
    )
    is_paid = serializers.BooleanField(read_only=True)

    class Meta:
        model = Payment
        fields = (
            "payment_id",
            "order",
            "start_datetime",
            "amount",
            "total_price",
            "currency",
            "provider",
            "provider_payment_id",
            "idempotency_key",
            "status",
            "paid_at",
            "is_paid",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("idempotency_key", "status", "paid_at")
        extra_kwargs = {
            "order": {"pk_field": serializers.UUIDField()},
            "currency": {"required": False},
        }

    def to_internal_value(self, data):
        if isinstance(data, Mapping) and "total_price" in data and "amount" not in data:
            data = data.copy()
            data["amount"] = data["total_price"]
        return super().to_internal_value(data)

    def validate_provider_payment_id(self, value):
        return value or None

    def create(self, validated_data):
        order = validated_data["order"]
        validated_data.setdefault("currency", order.currency)
        validated_data.setdefault("start_datetime", order.starts_at)
        return super().create(validated_data)
