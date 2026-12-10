from django.core.exceptions import ValidationError
from django.forms import ModelForm
from django.utils.translation import gettext

from apps.categories.models import Category


class CategoryAdminForm(ModelForm):
    """Admin form with validation for Category."""

    class Meta:
        model = Category
        fields = "__all__"

    def clean_slug(self) -> str:
        slug: str = self.cleaned_data["slug"].strip().lower()
        if not slug:
            raise ValidationError(gettext("Slug cannot be empty."))
        return slug
