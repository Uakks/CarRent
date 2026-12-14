from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.abstracts.models import Language, UUIDModel


class Review(UUIDModel):
    order = models.OneToOneField(
        "orders.RentalOrder", on_delete=models.PROTECT, related_name="review"
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    original_language = models.CharField(max_length=2, choices=Language.choices)
    comment_en = models.TextField(null=True, blank=True)
    comment_ru = models.TextField(null=True, blank=True)
    comment_kk = models.TextField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__range=(1, 5)),
                name="review_rating_one_to_five",
            ),
        ]

    def __str__(self) -> str:
        return f"Review for order {self.order_id} ({self.rating}/5)"

    def set_comment(self, text: str | None, language: str) -> None:
        for code in Language.values:
            setattr(self, f"comment_{code}", None)
        self.original_language = language
        setattr(self, f"comment_{language}", (text or "").strip() or None)
