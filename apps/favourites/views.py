# Python modules
from functools import partial
from typing import Any
from uuid import UUID

# Django modules
from django.db import (
    IntegrityError,
    transaction,
)
from django.db.models import QuerySet
from django.utils.translation import gettext as _

# Django REST Framework
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_202_ACCEPTED,
    HTTP_204_NO_CONTENT,
    HTTP_400_BAD_REQUEST,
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
from apps.cars.serializers.media import CarRecordFiltersSerializer
from apps.cars.services import currently_available_cars
from apps.favourites.models import Favourite
from apps.favourites.permissions import IsFavouriteOwner
from apps.favourites.serializers import (
    FavouriteBaseSerializer,
    FavouriteCarSerializer,
    FavouriteCreateSerializer,
    FavouriteListSerializer,
)
from apps.favourites.tasks import update_favourite_availability


class FavouriteViewSet(DRFResponseMixin, ViewSet):
    """
    ViewSet for handling Favourite-related endpoints.
    Every endpoint works only with favourites of the current user.
    """

    permission_classes = (IsAuthenticated, IsFavouriteOwner,)
    queryset = Favourite.objects.select_related(
        "car__category",
        "car__city",
        "car__model__brand",
    )
    serializer_class = FavouriteBaseSerializer

    # ----------------------------------------------
    # Helpers
    #
    def __get_user_favourites(
        self, request: DRFRequest, car: UUID | None = None
    ) -> QuerySet[Favourite]:
        """Get not deleted favourites of the current user with not deleted cars."""
        queryset = self.queryset.filter(
            user=request.user,
            deleted_at__isnull=True,
            car__deleted_at__isnull=True,
        ).order_by("-created_at", "id")
        if car is not None:
            queryset = queryset.filter(car_id=car)
        return queryset

    def __queue_availability_refresh(self, favourite: Favourite) -> None:
        """Refresh availability snapshot in Celery after the transaction commits."""
        transaction.on_commit(
            partial(update_favourite_availability.delay, str(favourite.pk)),
            robust=True,
        )

    def __create_favourite(self, serializer: FavouriteCreateSerializer) -> Favourite:
        """Save a favourite and queue its availability refresh."""
        with transaction.atomic():
            favourite: Favourite = serializer.save()
            self.__queue_availability_refresh(favourite)
        return favourite

    def __duplicate_response(self) -> DRFResponse:
        """Get 400 response when the car is already a favourite."""
        return DRFResponse(
            data={
                "car": [_("This car is already a favourite.")]
            },
            status=HTTP_400_BAD_REQUEST,
        )

    # ----------------------------------------------
    # CRUD
    #
    @validate_serializer_data(serializer_class=CarRecordFiltersSerializer)
    def list(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to list favourites of the current user.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                A paginated list of favourites with car cards.
        """
        return self.get_drf_response(
            request=request,
            data=self.__get_user_favourites(
                request, kwargs["validated_data"].get("car")
            ),
            serializer_class=FavouriteListSerializer,
            many=True,
            paginator=CustomPageNumberPagination(),
        )

    @validate_serializer_data(serializer_class=FavouriteCreateSerializer)
    def create(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle POST requests to add a car to favourites: {"car": "<car_id>"}.
        A previously deleted favourite of the same car is restored.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Created favourite.
        """
        try:
            favourite: Favourite = self.__create_favourite(kwargs["serializer"])
        except IntegrityError:
            # Parallel request has already added the same car
            return self.__duplicate_response()

        return self.get_drf_response(
            request=request,
            data=favourite,
            serializer_class=FavouriteListSerializer,
            status_code=HTTP_201_CREATED,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Favourite")
    def retrieve(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to retrieve a favourite by ID (owner or staff only).

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Favourite details.
        """
        favourite: Favourite = kwargs["object"]
        self.check_object_permissions(request=request, obj=favourite)

        return self.get_drf_response(
            request=request,
            data=favourite,
            serializer_class=FavouriteListSerializer,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Favourite")
    def destroy(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle DELETE requests to remove a car from favourites (soft delete).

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
        favourite: Favourite = kwargs["object"]
        self.check_object_permissions(request=request, obj=favourite)

        favourite.delete()

        return DRFResponse(
            status=HTTP_204_NO_CONTENT,
        )

    # ----------------------------------------------
    # Custom actions
    #
    @action(
        methods=("POST",),
        detail=False,
        url_path="toggle",
        url_name="toggle",
    )
    @validate_serializer_data(serializer_class=FavouriteCarSerializer)
    def toggle(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle POST requests to add the car to favourites or remove it
        if it is already there (the "heart" button): {"car": "<car_id>"}.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                {"car": ..., "is_favourite": true|false, "favourite": {...}|null}
        """
        car: Car = kwargs["validated_data"]["car"]
        existing_favourite: Favourite | None = self.__get_user_favourites(request).filter(
            car=car,
        ).first()

        if existing_favourite is not None:
            existing_favourite.delete()
            return DRFResponse(
                data={
                    "car": car.pk,
                    "is_favourite": False,
                    "favourite": None,
                },
                status=HTTP_200_OK,
            )

        serializer: FavouriteCreateSerializer = FavouriteCreateSerializer(
            data={"car": str(car.pk)},
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        try:
            favourite: Favourite = self.__create_favourite(serializer)
        except IntegrityError:
            return self.__duplicate_response()

        return DRFResponse(
            data={
                "car": car.pk,
                "is_favourite": True,
                "favourite": FavouriteListSerializer(
                    favourite,
                    context={"request": request},
                ).data,
            },
            status=HTTP_201_CREATED,
        )

    @action(
        methods=("GET",),
        detail=False,
        url_path="available",
        url_name="available",
    )
    @validate_serializer_data(serializer_class=CarRecordFiltersSerializer)
    def available(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to list favourites whose cars are available right now.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                A paginated list of favourites.
        """
        favourites = self.__get_user_favourites(
            request, kwargs["validated_data"].get("car")
        )
        available_favourites = favourites.filter(
            car__in=currently_available_cars(Car.objects.all()),
        )
        return self.get_drf_response(
            request=request,
            data=available_favourites,
            serializer_class=FavouriteListSerializer,
            many=True,
            paginator=CustomPageNumberPagination(),
        )

    @action(
        methods=("POST",),
        detail=True,
        url_path="refresh-availability",
        url_name="refresh_availability",
    )
    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Favourite")
    def refresh_availability(
        self,
        request: DRFRequest,
        *args: tuple[Any, ...],
        **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle POST requests to queue refresh of the favourite's availability snapshot.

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
        favourite: Favourite = kwargs["object"]
        self.check_object_permissions(request=request, obj=favourite)

        self.__queue_availability_refresh(favourite)

        return DRFResponse(
            data={
                "detail": _("Availability refresh queued.")
            },
            status=HTTP_202_ACCEPTED,
        )
