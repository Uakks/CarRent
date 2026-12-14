import uuid

from django.db import transaction
from django.db.models import QuerySet
from django.utils import translation
from django.utils.translation import gettext as _
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from apps.abstracts.rate_limits import rate_limit
from apps.cars.models import Car

from .caches import (
    MATCHES_RESULT_TTL,
    PREFERENCE_LIST_TTL,
    invalidate_preference_matches_cache,
    invalidate_user_preferences_cache,
    preference_matches_key,
    safe_cache_get,
    safe_cache_set,
    user_preferences_list_key,
)
from .models import MatchingPreference
from .pagination import MatchingPageNumberPagination
from .permissions import IsMatchingPreferenceOwner
from .serializers import (
    MatchedCarSerializer,
    MatchingDateRangeQuerySerializer,
    MatchingPreferenceCreateSerializer,
    MatchingPreferenceDetailSerializer,
    MatchingPreferenceListFiltersSerializer,
    MatchingPreferenceListSerializer,
    MatchingPreferenceUpdateSerializer,
    MatchingSearchQuerySerializer,
)
from .services import filter_cars_by_criteria, get_matching_cars_for_preference
from .tasks import refresh_single_preference_matches


class MatchingPreferenceViewSet(viewsets.ViewSet):
    """Manage saved matching preferences and find matching cars."""

    permission_classes = (IsMatchingPreferenceOwner,)
    pagination_class = MatchingPageNumberPagination
    lookup_value_regex = (
        r"[0-9a-fA-F]{32}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
    )

    def _base_queryset(self) -> QuerySet[MatchingPreference]:
        return MatchingPreference.objects.select_related(
            "city", "category", "brand"
        ).filter(deleted_at__isnull=True)

    def _get_object(
        self, request: Request, pk: uuid.UUID | str | None
    ) -> MatchingPreference:
        try:
            pref_uuid = uuid.UUID(str(pk))
        except (ValueError, TypeError) as exc:
            raise NotFound(_("Matching preference not found.")) from exc

        preference = self._base_queryset().filter(pk=pref_uuid).first()
        if preference is None:
            raise NotFound(_("Matching preference not found."))

        self.check_object_permissions(request, preference)
        return preference

    def _paginate_queryset(
        self, queryset: QuerySet[Car] | QuerySet[MatchingPreference], request: Request
    ) -> tuple[
        MatchingPageNumberPagination, list[Car] | list[MatchingPreference] | None
    ]:
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator, page

    @rate_limit(scope="user_or_ip", requests=120)
    def list(self, request: Request) -> Response:
        filters = MatchingPreferenceListFiltersSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        name = filters.validated_data.get("name")
        lang = translation.get_language() or "en"
        page_num = request.query_params.get("page", "1")
        page_size = request.query_params.get(
            "page_size", str(self.pagination_class.page_size)
        )
        cache_key = None
        if not request.user.is_superuser and not name:
            cache_key = user_preferences_list_key(
                request.user.pk, lang, page_num, page_size
            )
            cached = safe_cache_get(cache_key)
            if cached is not None:
                return Response(cached, status=status.HTTP_200_OK)

        queryset = self._base_queryset().order_by("-updated_at", "id")
        if not request.user.is_superuser:
            queryset = queryset.filter(user=request.user)
        if name:
            queryset = queryset.filter(name__icontains=name)

        paginator, page = self._paginate_queryset(queryset, request)
        serializer = MatchingPreferenceListSerializer(
            page, many=True, context={"request": request}
        )
        response = paginator.get_paginated_response(serializer.data)
        if cache_key is not None:
            safe_cache_set(cache_key, response.data, timeout=PREFERENCE_LIST_TTL)
        return response

    @rate_limit(scope="user_or_ip", requests=30)
    def create(self, request: Request) -> Response:
        serializer = MatchingPreferenceCreateSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            preference = serializer.save(user=request.user)
            invalidate_user_preferences_cache(request.user.pk)
            pref_id = str(preference.pk)
            transaction.on_commit(
                lambda: refresh_single_preference_matches.delay(pref_id)
            )

        output = MatchingPreferenceDetailSerializer(
            self._base_queryset().get(pk=preference.pk),
            context={"request": request},
        )
        return Response(output.data, status=status.HTTP_201_CREATED)

    @rate_limit(scope="user_or_ip", requests=120)
    def retrieve(self, request: Request, pk: uuid.UUID | str | None = None) -> Response:
        preference = self._get_object(request, pk)
        serializer = MatchingPreferenceDetailSerializer(
            preference, context={"request": request}
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    @rate_limit(scope="user_or_ip", requests=30)
    def update(self, request: Request, pk: uuid.UUID | str | None = None) -> Response:
        return self._save_update(request, pk, partial=False)

    @rate_limit(scope="user_or_ip", requests=30)
    def partial_update(
        self, request: Request, pk: uuid.UUID | str | None = None
    ) -> Response:
        return self._save_update(request, pk, partial=True)

    def _save_update(
        self, request: Request, pk: uuid.UUID | str | None, *, partial: bool
    ) -> Response:
        preference = self._get_object(request, pk)
        serializer = MatchingPreferenceUpdateSerializer(
            preference,
            data=request.data,
            partial=partial,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            preference = serializer.save()
            invalidate_user_preferences_cache(preference.user_id)
            invalidate_preference_matches_cache(preference.pk)
            pref_id = str(preference.pk)
            transaction.on_commit(
                lambda: refresh_single_preference_matches.delay(pref_id)
            )

        output = MatchingPreferenceDetailSerializer(
            self._base_queryset().get(pk=preference.pk),
            context={"request": request},
        )
        return Response(output.data, status=status.HTTP_200_OK)

    @rate_limit(scope="user_or_ip", requests=30)
    def destroy(self, request: Request, pk: uuid.UUID | str | None = None) -> Response:
        preference = self._get_object(request, pk)
        user_id = preference.user_id
        pref_id = preference.pk
        preference.delete()
        invalidate_user_preferences_cache(user_id)
        invalidate_preference_matches_cache(pref_id)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["get"], url_path="matches")
    @rate_limit(scope="user_or_ip", requests=60)
    def matches(self, request: Request, pk: uuid.UUID | str | None = None) -> Response:
        """Return paginated list of cars matching this saved preference."""
        preference = self._get_object(request, pk)
        query_serializer = MatchingDateRangeQuerySerializer(data=request.query_params)
        query_serializer.is_valid(raise_exception=True)
        starts_at = query_serializer.validated_data.get("starts_at")
        ends_at = query_serializer.validated_data.get("ends_at")

        lang = translation.get_language() or "en"
        page_num = request.query_params.get("page", "1")
        page_size = request.query_params.get(
            "page_size", str(self.pagination_class.page_size)
        )
        cache_key = preference_matches_key(
            preference.pk,
            lang,
            page_num,
            page_size,
            starts_at=starts_at.isoformat() if starts_at else "",
            ends_at=ends_at.isoformat() if ends_at else "",
        )
        cached = safe_cache_get(cache_key)
        if cached is not None:
            return Response(cached, status=status.HTTP_200_OK)

        cars_qs = get_matching_cars_for_preference(
            preference, starts_at=starts_at, ends_at=ends_at
        )
        paginator, page = self._paginate_queryset(cars_qs, request)
        serializer = MatchedCarSerializer(page, many=True, context={"request": request})
        response = paginator.get_paginated_response(serializer.data)
        safe_cache_set(cache_key, response.data, timeout=MATCHES_RESULT_TTL)
        return response

    @action(detail=True, methods=["post"], url_path="refresh")
    @rate_limit(scope="user_or_ip", requests=20)
    def refresh(self, request: Request, pk: uuid.UUID | str | None = None) -> Response:
        """Trigger a background refresh of cached matches for this preference."""
        preference = self._get_object(request, pk)
        invalidate_preference_matches_cache(preference.pk)
        refresh_single_preference_matches.delay(str(preference.pk))
        return Response(
            {
                "detail": _("Match refresh has been scheduled."),
                "preference_id": str(preference.pk),
            },
            status=status.HTTP_202_ACCEPTED,
        )

    @action(detail=False, methods=["get"], url_path="search")
    @rate_limit(scope="user_or_ip", requests=60)
    def search(self, request: Request) -> Response:
        """Ad-hoc car matching by query parameters without saving a preference."""
        query_serializer = MatchingSearchQuerySerializer(data=request.query_params)
        query_serializer.is_valid(raise_exception=True)
        params = query_serializer.validated_data

        cars_qs = filter_cars_by_criteria(
            city_id=params.get("city"),
            category_id=params.get("category"),
            brand_id=params.get("brand"),
            min_daily_price=params.get("min_daily_price"),
            max_daily_price=params.get("max_daily_price"),
            min_year=params.get("min_year"),
            min_seats=params.get("min_seats"),
            transmission=params.get("transmission"),
            fuel_type=params.get("fuel_type"),
            starts_at=params.get("starts_at"),
            ends_at=params.get("ends_at"),
        )
        paginator, page = self._paginate_queryset(cars_qs, request)
        serializer = MatchedCarSerializer(page, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)
