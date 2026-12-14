from datetime import datetime
from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import MatchingPreference


class MatchingPreferenceAdminForm(forms.ModelForm):
    class Meta:
        model = MatchingPreference
        fields = "__all__"

    def clean_name(self) -> str:
        name = (self.cleaned_data.get("name") or "").strip()
        if not name:
            raise forms.ValidationError(_("Preference name cannot be empty."))
        return name

    def clean_min_year(self) -> int | None:
        min_year = self.cleaned_data.get("min_year")
        if min_year is not None and (
            min_year < 1950 or min_year > datetime.now().year + 1
        ):
            raise forms.ValidationError(_("Enter a realistic minimum production year."))
        return min_year

    def clean_min_seats(self) -> int | None:
        min_seats = self.cleaned_data.get("min_seats")
        if min_seats is not None and (min_seats < 1 or min_seats > 50):
            raise forms.ValidationError(_("Minimum seats must be between 1 and 50."))
        return min_seats

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean()
        min_price = cleaned_data.get("min_daily_price")
        max_price = cleaned_data.get("max_daily_price")
        if min_price is not None and max_price is not None and min_price > max_price:
            self.add_error(
                "max_daily_price",
                _(
                    "Maximum daily price must be greater than or equal to "
                    "minimum daily price."
                ),
            )
        return cleaned_data
