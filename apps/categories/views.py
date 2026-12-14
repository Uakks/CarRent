from functools import partial
from typing import Any

from django.core.cache import cache
from django.db import transaction
from django.utils import translation
from rest_framework.decorators import action
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import HTTP_200_OK, HTTP_201_CREATED, HTTP_204_NO_CONTENT
from rest_framework.viewsets import ViewSet

from apps.abstracts.decorators import (
    find_queryset_object_by_query_pk,
    validate_serializer_data,
)
from apps.abstracts.mixins import DRFResponseMixin
from apps.abstracts.paginators import CustomPageNumberPagination
from apps.categories.models import Category, category_statistics_queryset
from apps.categories.permissions import CategoryPermission
from apps.categories.serializers import (
    CategoryBaseSerializer,
    CategoryCreateSerializer,
    CategoryDetailSerializer,
    CategoryListFiltersSerializer,
    CategoryListSerializer,
    CategoryUpdateSerializer,
)
from apps.categories.tasks import (
    category_statistics,
    refresh_category_statistics,
)


CATEGORY_LIST_CACHE_TIMEOUT = 60 * 5  # 5 minutes
CATEGORY_CACHE_VERSION_KEY = "categories:list:version"


class CategoryViewSet(DRFResponseMixin, ViewSet):
    """Pure ViewSet for managing car categories."""

    queryset = Category.objects
    serializer_class = CategoryBaseSerializer
    permission_classes = (CategoryPermission,)

    @staticmethod
    def _get_cache_version() -> int:
        version = cache.get(CATEGORY_CACHE_VERSION_KEY)
        if version is None:
            version = 1
            cache.set(CATEGORY_CACHE_VERSION_KEY, version, timeout=None)
        return version

    @staticmethod
    def _invalidate_cache(category: Category) -> None:
        version = cache.get(CATEGORY_CACHE_VERSION_KEY) or 1
        cache.set(CATEGORY_CACHE_VERSION_KEY, version + 1, timeout=None)
        cache.delete(f"categories:stats:{category.pk}")
        transaction.on_commit(
            partial(refresh_category_statistics.delay, str(category.pk)),
            robust=True,
        )

    @validate_serializer_data(serializer_class=CategoryListFiltersSerializer)
    def list(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Return active categories, optionally filtered by slug."""
        lang = translation.get_language() or "en"
        page = request.query_params.get("page", "1")
        page_size = request.query_params.get("page_size", "20")
        filters = kwargs["validated_data"]
        version = self._get_cache_version()
        slug = filters.get("slug", "")
        cache_key = (
            f"categories:list:v{version}:{lang}:p{page}:s{page_size}:{slug}"
        )

        cached_data = cache.get(cache_key)
        if cached_data is not None:
            return DRFResponse(data=cached_data, status=HTTP_200_OK)

        categories = category_statistics_queryset(
            self.queryset.filter(deleted_at__isnull=True, **filters)
        ).order_by("name_en", "pk")
        response = self.get_drf_response(
            request=request,
            data=categories,
            serializer_class=CategoryListSerializer,
            many=True,
            paginator=CustomPageNumberPagination(),
        )
        cache.set(cache_key, response.data, timeout=CATEGORY_LIST_CACHE_TIMEOUT)
        return response

    @validate_serializer_data(serializer_class=CategoryCreateSerializer)
    def create(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Create a new category (admin only)."""
        serializer: CategoryCreateSerializer = kwargs["serializer"]
        category: Category = serializer.save()
        self._invalidate_cache(category)
        return self.get_drf_response(
            request=request,
            data=category,
            serializer_class=CategoryDetailSerializer,
            status_code=HTTP_201_CREATED,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Category")
    def retrieve(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Retrieve a single category by UUID."""
        category: Category = kwargs["object"]
        return self.get_drf_response(
            request=request,
            data=category,
            serializer_class=CategoryDetailSerializer,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Category")
    @validate_serializer_data(serializer_class=CategoryUpdateSerializer)
    def update(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Full update of a category (admin only)."""
        category: Category = kwargs["object"]
        self.check_object_permissions(request, category)
        serializer: CategoryUpdateSerializer = kwargs["serializer"]
        updated_category: Category = serializer.save()
        self._invalidate_cache(updated_category)
        return self.get_drf_response(
            request=request,
            data=updated_category,
            serializer_class=CategoryDetailSerializer,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Category")
    @validate_serializer_data(serializer_class=CategoryUpdateSerializer)
    def partial_update(
        self, request: DRFRequest, *args: Any, **kwargs: Any
    ) -> DRFResponse:
        """Partial update of a category (admin only)."""
        category: Category = kwargs["object"]
        self.check_object_permissions(request, category)
        serializer: CategoryUpdateSerializer = kwargs["serializer"]
        updated_category: Category = serializer.save()
        self._invalidate_cache(updated_category)
        return self.get_drf_response(
            request=request,
            data=updated_category,
            serializer_class=CategoryDetailSerializer,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Category")
    def destroy(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Soft delete a category (admin only)."""
        category: Category = kwargs["object"]
        self.check_object_permissions(request, category)
        category.delete()
        self._invalidate_cache(category)
        return DRFResponse(status=HTTP_204_NO_CONTENT)

    @action(methods=("GET",), detail=True, url_path="stats", url_name="stats")
    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Category")
    def stats(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Return cached statistics for a category."""
        category: Category = kwargs["object"]
        stats_key = f"categories:stats:{category.pk}"
        data = cache.get(stats_key)
        if data is None:
            annotated_category = category_statistics_queryset(
                Category.objects.filter(pk=category.pk)
            ).get()
            data = category_statistics(annotated_category)
            cache.set(stats_key, data, timeout=60 * 10)
        return DRFResponse(data=data, status=HTTP_200_OK)
