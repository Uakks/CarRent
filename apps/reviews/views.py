import hashlib

from django.core.cache import cache
from django.db import transaction
from django.utils import translation
from django.utils.translation import gettext_lazy
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ViewSet

from apps.abstracts.decorators import find_queryset_object_by_query_pk, throttle, validate_serializer_data
from apps.abstracts.mixins import DRFResponseMixin
from apps.abstracts.paginators import CustomCursorPagination

from .models import Review
from .permissions import IsReviewAuthorOrAdmin
from .serializers import ReviewFilterSerializer, ReviewListSerializer, ReviewWriteSerializer
from .tasks import invalidate_reviews_cache, translate_review

REVIEWS = Review.objects.filter(deleted_at__isnull=True, order__deleted_at__isnull=True).select_related("order__renter")
REVIEW = gettext_lazy("Review")


def after_write(review_id=None):
    transaction.on_commit(invalidate_reviews_cache)
    if review_id:
        transaction.on_commit(lambda: translate_review.delay(str(review_id)))


class ReviewViewSet(DRFResponseMixin, ViewSet):
    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]
        if self.action in ("partial_update", "destroy"):
            return [IsAuthenticated(), IsReviewAuthorOrAdmin()]
        return [IsAuthenticated()]

    @validate_serializer_data(ReviewFilterSerializer, source="query_params")
    def list(self, request, *args, serializer, **kwargs):
        filters = serializer.validated_data
        params = request.query_params
        cache_key = "reviews:list:{}:{}:{}:{}:{}:{}".format(
            translation.get_language(), filters.get("car"), filters.get("order"), filters.get("rating"),
            params.get("page_size"), hashlib.md5(params.get("cursor", "").encode()).hexdigest())
        if (data := cache.get(cache_key)) is not None:
            return Response(data)

        queryset = REVIEWS.all()
        if filters.get("car"):
            queryset = queryset.filter(order__car_id=filters["car"])
        if filters.get("order"):
            queryset = queryset.filter(order_id=filters["order"])
        if filters.get("rating"):
            queryset = queryset.filter(rating__in=filters["rating"].split(","))
        response = self.get_drf_response(request, queryset, ReviewListSerializer, paginator=CustomCursorPagination())
        cache.set(cache_key, response.data, 300)
        return response

    @find_queryset_object_by_query_pk(REVIEWS, REVIEW)
    def retrieve(self, request, pk=None, *, requested_object):
        return self.get_drf_response(request, requested_object, ReviewListSerializer)

    @throttle(rate="5/m")
    @validate_serializer_data(ReviewWriteSerializer)
    def create(self, request, *args, serializer, **kwargs):
        review = serializer.save()
        after_write(review.pk)
        return self.get_drf_response(request, review, ReviewListSerializer, status_code=201)

    @throttle(rate="20/m")
    @find_queryset_object_by_query_pk(REVIEWS, REVIEW)
    @validate_serializer_data(ReviewWriteSerializer)
    def partial_update(self, request, pk=None, *, requested_object, serializer):
        self.check_object_permissions(request, requested_object)
        review = serializer.save()
        after_write(review.pk)
        return self.get_drf_response(request, review, ReviewListSerializer)

    @throttle(rate="20/m")
    @find_queryset_object_by_query_pk(REVIEWS, REVIEW)
    def destroy(self, request, pk=None, *, requested_object):
        self.check_object_permissions(request, requested_object)
        requested_object.delete()
        after_write()
        return Response(status=204)