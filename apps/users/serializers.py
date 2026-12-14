from typing import Any

from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from .models import CustomUser


class UserReadSerializer(serializers.ModelSerializer):
    class GroupSerializer(serializers.ModelSerializer):
        class Meta:
            model = Group
            fields = ("id", "name")
            read_only_fields = fields

    groups = GroupSerializer(many=True, read_only=True)

    class Meta:
        model = CustomUser
        fields = (
            "id", "email", "first_name", "last_name", "phone",
            "preferred_language", "is_active", "date_joined", "groups",
        )
        read_only_fields = fields

    def get_fields(self) -> dict[str, serializers.Field]:
        fields = super().get_fields()
        request = self.context.get("request")
        if request is None or not request.user.is_superuser:
            fields.pop("groups")
        return fields


class UserListFiltersSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False)
    is_active = serializers.BooleanField(required=False)


class UserWriteSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, trim_whitespace=False, max_length=128, required=False
    )
    current_password = serializers.CharField(
        write_only=True, trim_whitespace=False, max_length=128, required=False
    )

    class Meta:
        model = CustomUser
        fields = (
            'id', 'email', 'first_name', 'last_name', 'phone', 'preferred_language',
            'password', 'current_password', 'is_active', 'date_joined',
        )
        read_only_fields = ('is_active', 'date_joined')

    def validate_phone(self, value: str | None) -> str | None:
        return value or None

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        current_password = attrs.pop('current_password', None)
        if self.instance is None and 'password' not in attrs:
            raise serializers.ValidationError({'password': _('This field is required.')})
        changes_credentials = 'password' in attrs or (
            self.instance is not None
            and attrs.get("email", self.instance.email) != self.instance.email
        )
        if self.instance is not None and changes_credentials:
            actor = self.context['request'].user
            if actor == self.instance and not self.instance.check_password(
                current_password
            ):
                raise serializers.ValidationError(
                    {"current_password": _("Enter your current password.")}
                )
            if actor != self.instance and self.instance.is_superuser:
                raise serializers.ValidationError(
                    _("Superusers must update their own credentials.")
                )
        if 'password' not in attrs:
            return attrs
        names = ('email', 'first_name', 'last_name')
        identity = {
            name: attrs.get(name, getattr(self.instance, name, ""))
            for name in names
        }
        try:
            validate_password(attrs['password'], CustomUser(**identity))
        except ValidationError as exc:
            raise serializers.ValidationError({'password': exc.messages}) from exc
        return attrs

    def validate_email(self, value: str) -> str:
        return CustomUser.objects.normalize_email(value)

    def create(self, validated_data: dict[str, Any]) -> CustomUser:
        return CustomUser.objects.create_user(**validated_data)

    def update(
        self, instance: CustomUser, validated_data: dict[str, Any]
    ) -> CustomUser:
        password = validated_data.pop('password', None)
        changed_fields = list(validated_data)
        for name, value in validated_data.items():
            setattr(instance, name, value)
        if password is not None:
            instance.set_password(password)
            changed_fields.append('password')
        if changed_fields:
            instance.save(update_fields=[*changed_fields, 'updated_at'])
        return instance
