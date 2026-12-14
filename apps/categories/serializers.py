from typing import Optional

from rest_framework.serializers import (
    IntegerField,
    ModelSerializer,
    Serializer,
    SerializerMethodField,
    SlugField,
)

from apps.abstracts.localization import localized_value
from apps.categories.models import Category


class CategoryBaseSerializer(ModelSerializer):
    """Base serializer for Category model."""

    class Meta:
        model = Category
        fields = "__all__"


class CategoryListSerializer(CategoryBaseSerializer):
    """Serializer for listing categories with localized name and description."""

    name = SerializerMethodField()
    description = SerializerMethodField()
    cars_count = IntegerField(source="active_cars_count", read_only=True)

    class Meta(CategoryBaseSerializer.Meta):
        fields = (
            "id",
            "slug",
            "name",
            "description",
            "cars_count",
        )

    def get_name(self, obj: Category) -> str:
        return localized_value(obj, "name") or obj.name_en

    def get_description(self, obj: Category) -> Optional[str]:
        return localized_value(obj, "description")


class CategoryDetailSerializer(CategoryListSerializer):
    """Detailed category serializer including all language fields."""

    class Meta(CategoryListSerializer.Meta):
        fields = (
            "id",
            "slug",
            "name",
            "description",
            "name_en",
            "name_ru",
            "name_kk",
            "description_en",
            "description_ru",
            "description_kk",
            "created_at",
            "updated_at",
        )


class CategoryCreateSerializer(CategoryBaseSerializer):
    """Serializer for creating a category."""

    class Meta(CategoryBaseSerializer.Meta):
        fields = (
            "slug",
            "name_en",
            "name_ru",
            "name_kk",
            "description_en",
            "description_ru",
            "description_kk",
        )


class CategoryUpdateSerializer(CategoryCreateSerializer):
    """Serializer for updating a category."""


class CategoryListFiltersSerializer(Serializer):
    slug = SlugField(required=False, max_length=100)
