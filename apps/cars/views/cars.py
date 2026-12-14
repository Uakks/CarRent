# Python modules
from functools import partial
from typing import (
    Any,
    Optional,
)

# Django modules
from django.db import transaction
from django.db.models import (
    Q,
    QuerySet,
)
from django.utils import translation
from django.utils.translation import gettext as _

# Django REST Framework
from rest_framework.decorators import action
from rest_framework.permissions import (
    AllowAny,
    BasePermission,
    IsAuthenticated,
)
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_202_ACCEPTED,
    HTTP_204_NO_CONTENT,
    HTTP_400_BAD_REQUEST,
    HTTP_404_NOT_FOUND,
)
from rest_framework.viewsets import ViewSet

# Project modules
from apps.abstracts.decorators import (
    find_queryset_object_by_query_pk,
    validate_serializer_data,
)
from apps.abstracts.mixins import DRFResponseMixin
from apps.abstracts.paginators import CustomPageNumberPagination
from apps.cars.models import Car
from apps.cars.permissions import (
    IsCarOwnerOrStaff,
    may_manage_car,
)
from apps.cars.serializers.cars import (
    AvailabilityWindowSerializer,
    AvailableCarsFiltersSerializer,
    CarBaseSerializer,
    CarCreateSerializer,
    CarDetailSerializer,
    CarFiltersSerializer,
    CarListSerializer,
    CarUpdateSerializer,
    OwnedCarFiltersSerializer,
)
from apps.cars.services import (
    LIST_CACHE_TIMEOUT,
    available_cars,
    build_list_cache_key,
    cache_get,
    cache_set,
    get_car_summary,
    has_open_orders,
    invalidate_list_cache,
)
from apps.cars.tasks import refresh_car_summary


class CarViewSet(DRFResponseMixin, ViewSet):
    """
    ViewSet for handling Car-related endpoints.

    Public: list, retrieve, available, availability.
    Authenticated: create, mine.
    Owner or staff: update, partial_update, destroy, summary, refresh-summary.
    """

    PUBLIC_ACTIONS = (
        "list",
        "retrieve",
        "available",
        "availability",
    )
    AUTHENTICATED_ACTIONS = (
        "create",
        "mine",
    )
    DEFAULT_ORDERING = (
        "price_per_day",
        "car_id",
    )

    queryset = Car.objects.select_related(
        "category",
        "city",
        "model__brand",
    )
    serializer_class = CarBaseSerializer

    def get_permissions(self) -> list[BasePermission]:
        """Get permissions depending on the action."""
        if self.action in self.PUBLIC_ACTIONS:
            return [AllowAny()]
        if self.action in self.AUTHENTICATED_ACTIONS:
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsCarOwnerOrStaff()]

    # ----------------------------------------------
    # Helpers
    #
    def __get_active_cars(self) -> QuerySet[Car]:
        """Get listed (active and not deleted) cars."""
        return self.queryset.filter(
            status=Car.Status.ACTIVE,
            deleted_at__isnull=True,
        )

    def __filter_cars(
        self,
        queryset: QuerySet[Car],
        filters: dict[str, Any],
    ) -> QuerySet[Car]:
        """
        Apply validated list filters and ordering to the queryset.

        Parameters:
            queryset: QuerySet[Car]
                Cars to filter.
            filters: dict
                Validated data of CarFiltersSerializer.

        Returns:
            QuerySet[Car]
                Filtered and ordered cars.
        """
        lookups: dict[str, str] = {
            "category": "category_id",
            "city": "city_id",
            "brand": "model__brand_id",
            "transmission": "transmission",
            "fuel_type": "fuel_type",
            "min_price": "price_per_day__gte",
            "max_price": "price_per_day__lte",
            "min_year": "year__gte",
            "min_seats": "seats__gte",
        }
        queryset = queryset.filter(**{
            lookup: filters[name]
            for name, lookup in lookups.items()
            if name in filters
        })

        search: Optional[str] = filters.get("search")
        if search:
            queryset = queryset.filter(
                Q(model__name__icontains=search) |
                Q(model__brand__name__icontains=search)
            )

        ordering: Optional[str] = filters.get("ordering")
        if ordering:
            return queryset.order_by(ordering, "car_id")
        return queryset.order_by(*self.DEFAULT_ORDERING)

    def __is_visible(self, request: DRFRequest, car: Car) -> bool:
        """Inactive cars are visible only to their owner and staff."""
        return car.status == Car.Status.ACTIVE or may_manage_car(
            user=request.user,
            car=car,
        )

    def __not_found_response(self) -> DRFResponse:
        """Get 404 response for a car which the user can't see."""
        return DRFResponse(
            data={
                "details": [_("Car hasn't been found.")]
            },
            status=HTTP_404_NOT_FOUND,
        )

    # ----------------------------------------------
    # CRUD
    #
    @validate_serializer_data(serializer_class=CarFiltersSerializer)
    def list(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to list active cars (cached in Redis).

        Query parameters:
            category, city, brand, transmission, fuel_type, min_price, max_price,
            min_year, min_seats, search, ordering, page, page_size.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                A paginated list of cars.
        """
        cache_key: str = build_list_cache_key(
            language=translation.get_language(),
            query_params=request.query_params.dict(),
        )
        cached_data: Optional[dict[str, Any]] = cache_get(cache_key)
        if cached_data is not None:
            return DRFResponse(
                data=cached_data,
                status=HTTP_200_OK,
            )

        cars: QuerySet[Car] = self.__filter_cars(
            queryset=self.__get_active_cars(),
            filters=kwargs["validated_data"],
        )
        paginator: CustomPageNumberPagination = CustomPageNumberPagination()
        page: list[Car] = paginator.paginate_queryset(
            queryset=cars,
            request=request,
            view=self,
        )
        serializer: CarListSerializer = CarListSerializer(
            page,
            many=True,
            context={"request": request},
        )
        data: dict[str, Any] = paginator.get_dict_response(list(serializer.data))
        cache_set(
            key=cache_key,
            value=data,
            timeout=LIST_CACHE_TIMEOUT,
        )
        return DRFResponse(
            data=data,
            status=HTTP_200_OK,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Car")
    def retrieve(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to retrieve a car by ID.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Car details (private fields only for the owner and staff).
        """
        car: Car = kwargs["object"]
        if not self.__is_visible(request=request, car=car):
            return self.__not_found_response()

        return self.get_drf_response(
            request=request,
            data=car,
            serializer_class=CarDetailSerializer,
        )

    @validate_serializer_data(serializer_class=CarCreateSerializer)
    def create(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle POST requests to create a new car owned by the current user.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Created car details.
        """
        serializer: CarCreateSerializer = kwargs["serializer"]

        with transaction.atomic():
            car: Car = serializer.save()
            transaction.on_commit(invalidate_list_cache)

        return self.get_drf_response(
            request=request,
            data=car,
            serializer_class=CarDetailSerializer,
            status_code=HTTP_201_CREATED,
        )

    def __update(
        self,
        request: DRFRequest,
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Common logic of update and partial_update."""
        car: Car = kwargs["object"]
        self.check_object_permissions(request=request, obj=car)

        serializer: CarUpdateSerializer = kwargs["serializer"]
        with transaction.atomic():
            updated_car: Car = serializer.save()
            transaction.on_commit(invalidate_list_cache)

        return self.get_drf_response(
            request=request,
            data=updated_car,
            serializer_class=CarDetailSerializer,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Car")
    @validate_serializer_data(serializer_class=CarUpdateSerializer)
    def update(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle PUT requests to update a car (owner or staff only).

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Updated car details.
        """
        return self.__update(request=request, **kwargs)

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Car")
    @validate_serializer_data(serializer_class=CarUpdateSerializer)
    def partial_update(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle PATCH requests to partially update a car (owner or staff only).

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Updated car details.
        """
        return self.__update(request=request, **kwargs)

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Car")
    def destroy(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle DELETE requests to soft delete a car (owner or staff only).
        A car with open rental orders can't be deleted.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Empty response with 204 status.
        """
        car: Car = kwargs["object"]
        self.check_object_permissions(request=request, obj=car)

        if has_open_orders(car):
            return DRFResponse(
                data={
                    "details": [_("This car has an open rental order.")]
                },
                status=HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            car.delete()
            transaction.on_commit(invalidate_list_cache)

        return DRFResponse(
            status=HTTP_204_NO_CONTENT,
        )

    # ----------------------------------------------
    # Custom actions
    #
    @action(
        methods=("GET",),
        detail=False,
        url_path="mine",
        url_name="mine",
    )
    @validate_serializer_data(serializer_class=OwnedCarFiltersSerializer)
    def mine(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to list cars of the current user (including inactive).

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                A paginated list of the user's cars.
        """
        my_cars: QuerySet[Car] = self.queryset.filter(
            owner=request.user,
            deleted_at__isnull=True,
            **kwargs["validated_data"],
        ).order_by("-created_at", "car_id")

        return self.get_drf_response(
            request=request,
            data=my_cars,
            serializer_class=CarDetailSerializer,
            many=True,
            paginator=CustomPageNumberPagination(),
        )

    @action(
        methods=("GET",),
        detail=False,
        url_path="available",
        url_name="available",
    )
    @validate_serializer_data(serializer_class=AvailableCarsFiltersSerializer)
    def available(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to list cars available for the whole period.

        Query parameters:
            starts_at, ends_at (required) and the filters of the cars list.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                A paginated list of available cars.
        """
        filters: dict[str, Any] = kwargs["validated_data"]
        cars: QuerySet[Car] = available_cars(
            queryset=self.__filter_cars(
                queryset=self.__get_active_cars(),
                filters=filters,
            ),
            starts_at=filters["starts_at"],
            ends_at=filters["ends_at"],
        )
        return self.get_drf_response(
            request=request,
            data=cars,
            serializer_class=CarListSerializer,
            many=True,
            paginator=CustomPageNumberPagination(),
        )

    @action(
        methods=("GET",),
        detail=True,
        url_path="availability",
        url_name="availability",
    )
    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Car")
    @validate_serializer_data(serializer_class=AvailabilityWindowSerializer)
    def availability(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to check if the car is available for the period.

        Query parameters:
            starts_at, ends_at (required).

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                {"car_id": ..., "available": true|false}
        """
        car: Car = kwargs["object"]
        if not self.__is_visible(request=request, car=car):
            return self.__not_found_response()

        window: dict[str, Any] = kwargs["validated_data"]
        is_available: bool = available_cars(
            queryset=Car.objects.filter(pk=car.pk),
            starts_at=window["starts_at"],
            ends_at=window["ends_at"],
        ).exists()

        return DRFResponse(
            data={
                "car_id": car.pk,
                "available": is_available,
            },
            status=HTTP_200_OK,
        )

    @action(
        methods=("GET",),
        detail=True,
        url_path="summary",
        url_name="summary",
    )
    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Car")
    def summary(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to get car statistics for the next 30 days
        (owner or staff only). Served from Redis cache when possible.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Photo, availability block and rental counts.
        """
        car: Car = kwargs["object"]
        self.check_object_permissions(request=request, obj=car)

        return DRFResponse(
            data=get_car_summary(car.pk),
            status=HTTP_200_OK,
        )

    @action(
        methods=("POST",),
        detail=True,
        url_path="refresh-summary",
        url_name="refresh_summary",
    )
    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Car")
    def refresh_summary(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle POST requests to queue recalculation of the car summary
        in Celery (owner or staff only).

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Response with 202 status.
        """
        car: Car = kwargs["object"]
        self.check_object_permissions(request=request, obj=car)

        transaction.on_commit(
            partial(refresh_car_summary.delay, str(car.pk)),
            robust=True,
        )
        return DRFResponse(
            data={
                "detail": _("Car summary refresh queued.")
            },
            status=HTTP_202_ACCEPTED,
        )
