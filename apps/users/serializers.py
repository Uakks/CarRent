from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from .models import CustomUser


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128, required=False)
    current_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128, required=False)

    class Meta:
        model = CustomUser
        fields = (
            'id', 'email', 'first_name', 'last_name', 'phone', 'preferred_language',
            'password', 'current_password', 'is_active', 'date_joined',
        )
        read_only_fields = ('is_active', 'date_joined')

    def validate_phone(self, value):
        return value or None

    def validate(self, attrs):
        current_password = attrs.pop('current_password', None)
        if self.instance is None and 'password' not in attrs:
            raise serializers.ValidationError({'password': _('This field is required.')})
        changes_credentials = 'password' in attrs or (
            self.instance is not None and attrs.get('email', self.instance.email) != self.instance.email
        )
        if self.instance is not None and changes_credentials:
            actor = self.context['request'].user
            if actor == self.instance and not self.instance.check_password(current_password):
                raise serializers.ValidationError({'current_password': _('Enter your current password.')})
            if actor != self.instance and self.instance.is_superuser:
                raise serializers.ValidationError(_('Superusers must update their own credentials.'))
        if 'password' not in attrs:
            return attrs
        names = ('email', 'first_name', 'last_name')
        identity = {name: attrs.get(name, getattr(self.instance, name, '')) for name in names}
        try:
            validate_password(attrs['password'], CustomUser(**identity))
        except ValidationError as exc:
            raise serializers.ValidationError({'password': exc.messages}) from exc
        return attrs

    def validate_email(self, value):
        return CustomUser.objects.normalize_email(value)

    def create(self, validated_data):
        return CustomUser.objects.create_user(**validated_data)

    def update(self, instance, validated_data):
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