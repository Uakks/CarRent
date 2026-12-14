# Python modules
from datetime import datetime
from typing import (
    Any,
    Optional,
)

# Django modules
from django.db import transaction
from django.db.models import QuerySet
from django.utils.translation import gettext as _

# Django REST Framework
from rest_framework.parsers import (
    FormParser,
    JSONParser,
    MultiPartParser,
)
from rest_framework.permissions import (
    AllowAny,
    BasePermission,
    IsAuthenticated,
)
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import (
    HTTP_201_CREATED,
    HTTP_204_NO_CONTENT,
    HTTP_400_BAD_REQUEST,
    HTTP_403_FORBIDDEN,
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
from apps.cars.models import (
    AvailabilityBlock,
    Car,
    CarPhoto,
)
from apps.cars.permissions import (
    IsCarRecordOwnerOrStaff,
    may_manage_car,
)
from apps.cars.serializers.media import (
    AvailabilityBlockBaseSerializer,
    AvailabilityBlockCreateSerializer,
    AvailabilityBlockListSerializer,
    AvailabilityBlockUpdateSerializer,
    CarPhotoBaseSerializer,
    CarPhotoCreateSerializer,
    CarPhotoListSerializer,
    CarPhotosFiltersSerializer,
    CarPhotoUpdateSerializer,
    CarRecordFiltersSerializer,
)
from apps.cars.services import overlapping_blocks
from apps.orders.services import blocking_orders


def lock_car(car: Car) -> Car:
    """Lock the car row until the end of the transaction (parallel requests wait)."""
    return Car.objects.select_for_update().get(pk=car.pk)


def forbidden_response() -> DRFResponse:
    """Get 403 response for records of somebody else's car."""
    return DRFResponse(
        data={"details": [_("You can only manage records for your own cars.")]},
        status=HTTP_403_FORBIDDEN,
    )


class CarPhotoViewSet(DRFResponseMixin, ViewSet):
    """
    ViewSet for handling CarPhoto endpoints.

    Public: list (?car= is required).
    Owner of the car or staff: create (multipart), partial_update (position), destroy.
    """

    parser_classes = (MultiPartParser, FormParser, JSONParser)
    queryset = CarPhoto.objects.select_related("car")
    serializer_class = CarPhotoBaseSerializer

    def get_permissions(self) -> list[BasePermission]:
        """Anyone can see photos, only authenticated owners can change them."""
        if self.action == "list":
            return [AllowAny()]
        return [IsAuthenticated(), IsCarRecordOwnerOrStaff()]

    def __position_error(
        self, car: Car, position: int, photo: Optional[CarPhoto] = None
    ) -> Optional[DRFResponse]:
        """Get 400 response if the position is already used by another photo of the car."""
        photos: QuerySet[CarPhoto] = CarPhoto.objects.filter(
            car=car,
            position=position,
            deleted_at__isnull=True,
        )
        if photo is not None:
            photos = photos.exclude(pk=photo.pk)
        if not photos.exists():
            return None
        return DRFResponse(
            data={"position": [_("This position is already in use.")]},
            status=HTTP_400_BAD_REQUEST,
        )

    @validate_serializer_data(serializer_class=CarPhotosFiltersSerializer)
    def list(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to list photos of one car (?car=<car_id>).
        Photos of inactive cars are visible only to the owner and staff.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Photos ordered by position.
        """
        car: Optional[Car] = Car.objects.filter(
            pk=kwargs["validated_data"]["car"],
            deleted_at__isnull=True,
        ).first()
        if car is None or (
            car.status != Car.Status.ACTIVE and not may_manage_car(request.user, car)
        ):
            return DRFResponse(
                data={"details": [_("Car hasn't been found.")]},
                status=HTTP_404_NOT_FOUND,
            )

        return self.get_drf_response(
            request=request,
            data=car.photos.filter(deleted_at__isnull=True).order_by("position"),
            serializer_class=CarPhotoListSerializer,
            many=True,
        )

    @validate_serializer_data(serializer_class=CarPhotoCreateSerializer)
    def create(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle POST requests (multipart/form-data: car, image, position) to upload a photo.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Uploaded photo.
        """
        serializer: CarPhotoCreateSerializer = kwargs["serializer"]
        car: Car = serializer.validated_data["car"]
        if not may_manage_car(request.user, car):
            return forbidden_response()

        with transaction.atomic():
            car = lock_car(car)
            error: Optional[DRFResponse] = self.__position_error(
                car=car,
                position=serializer.validated_data["position"],
            )
            if error:
                return error
            photo: CarPhoto = serializer.save(car=car)

        return self.get_drf_response(
            request=request,
            data=photo,
            serializer_class=CarPhotoListSerializer,
            status_code=HTTP_201_CREATED,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Photo")
    @validate_serializer_data(serializer_class=CarPhotoUpdateSerializer)
    def partial_update(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle PATCH requests to change the position of a photo.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Updated photo.
        """
        photo: CarPhoto = kwargs["object"]
        self.check_object_permissions(request=request, obj=photo)
        serializer: CarPhotoUpdateSerializer = kwargs["serializer"]

        with transaction.atomic():
            lock_car(photo.car)
            position: int = serializer.validated_data.get("position", photo.position)
            error: Optional[DRFResponse] = self.__position_error(
                car=photo.car,
                position=position,
                photo=photo,
            )
            if error:
                return error
            updated_photo: CarPhoto = serializer.save()

        return self.get_drf_response(
            request=request,
            data=updated_photo,
            serializer_class=CarPhotoListSerializer,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Photo")
    def destroy(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle DELETE requests to soft delete a photo.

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
        photo: CarPhoto = kwargs["object"]
        self.check_object_permissions(request=request, obj=photo)
        photo.delete()
        return DRFResponse(
            status=HTTP_204_NO_CONTENT,
        )


class AvailabilityBlockViewSet(DRFResponseMixin, ViewSet):
    """
    ViewSet for handling AvailabilityBlock endpoints.
    Only owners of the cars (and staff) can see and manage blocks.
    A block can't overlap rental orders or other blocks of the car.
    """

    permission_classes = (
        IsAuthenticated,
        IsCarRecordOwnerOrStaff,
    )
    queryset = AvailabilityBlock.objects.select_related("car")
    serializer_class = AvailabilityBlockBaseSerializer

    def __overlap_error(
        self,
        car: Car,
        starts_at: datetime,
        ends_at: datetime,
        block: Optional[AvailabilityBlock] = None,
    ) -> Optional[DRFResponse]:
        """Get 400 response if the period overlaps a rental order or another block."""
        if blocking_orders(car.pk, starts_at, ends_at).exists():
            return DRFResponse(
                data={"starts_at": [_("This period overlaps a rental order.")]},
                status=HTTP_400_BAD_REQUEST,
            )

        blocks: QuerySet[AvailabilityBlock] = overlapping_blocks(
            car.pk, starts_at, ends_at
        )
        if block is not None:
            blocks = blocks.exclude(pk=block.pk)
        if blocks.exists():
            return DRFResponse(
                data={"starts_at": [_("This period overlaps an availability block.")]},
                status=HTTP_400_BAD_REQUEST,
            )
        return None

    @validate_serializer_data(serializer_class=CarRecordFiltersSerializer)
    def list(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to list blocks of the user's cars (?car= to filter).

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                A paginated list of blocks.
        """
        blocks: QuerySet[AvailabilityBlock] = self.queryset.filter(
            deleted_at__isnull=True,
            car__deleted_at__isnull=True,
        )
        if not request.user.is_staff:
            blocks = blocks.filter(car__owner=request.user)

        car_id: Optional[Any] = kwargs["validated_data"].get("car")
        if car_id:
            blocks = blocks.filter(car_id=car_id)

        return self.get_drf_response(
            request=request,
            data=blocks.order_by("starts_at", "id"),
            serializer_class=AvailabilityBlockListSerializer,
            many=True,
            paginator=CustomPageNumberPagination(),
        )

    @find_queryset_object_by_query_pk(
        queryset=queryset, entity_name="Availability block"
    )
    def retrieve(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle GET requests to retrieve a block (owner of the car or staff)."""
        block: AvailabilityBlock = kwargs["object"]
        self.check_object_permissions(request=request, obj=block)
        return self.get_drf_response(
            request=request,
            data=block,
            serializer_class=AvailabilityBlockListSerializer,
        )

    @validate_serializer_data(serializer_class=AvailabilityBlockCreateSerializer)
    def create(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle POST requests to create a block: {car, starts_at, ends_at, reason}.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Created block.
        """
        serializer: AvailabilityBlockCreateSerializer = kwargs["serializer"]
        data: dict[str, Any] = serializer.validated_data
        car: Car = data["car"]
        if not may_manage_car(request.user, car):
            return forbidden_response()

        with transaction.atomic():
            car = lock_car(car)
            error: Optional[DRFResponse] = self.__overlap_error(
                car=car,
                starts_at=data["starts_at"],
                ends_at=data["ends_at"],
            )
            if error:
                return error
            block: AvailabilityBlock = serializer.save(car=car)

        return self.get_drf_response(
            request=request,
            data=block,
            serializer_class=AvailabilityBlockListSerializer,
            status_code=HTTP_201_CREATED,
        )

    @find_queryset_object_by_query_pk(
        queryset=queryset, entity_name="Availability block"
    )
    @validate_serializer_data(serializer_class=AvailabilityBlockUpdateSerializer)
    def partial_update(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle PATCH requests to change the period or reason of a block.

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                Updated block.
        """
        block: AvailabilityBlock = kwargs["object"]
        self.check_object_permissions(request=request, obj=block)
        serializer: AvailabilityBlockUpdateSerializer = kwargs["serializer"]
        data: dict[str, Any] = serializer.validated_data

        with transaction.atomic():
            lock_car(block.car)
            error: Optional[DRFResponse] = self.__overlap_error(
                car=block.car,
                starts_at=data.get("starts_at", block.starts_at),
                ends_at=data.get("ends_at", block.ends_at),
                block=block,
            )
            if error:
                return error
            updated_block: AvailabilityBlock = serializer.save()

        return self.get_drf_response(
            request=request,
            data=updated_block,
            serializer_class=AvailabilityBlockListSerializer,
        )

    @find_queryset_object_by_query_pk(
        queryset=queryset, entity_name="Availability block"
    )
    def destroy(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle DELETE requests to soft delete a block (owner of the car or staff)."""
        block: AvailabilityBlock = kwargs["object"]
        self.check_object_permissions(request=request, obj=block)
        block.delete()
        return DRFResponse(
            status=HTTP_204_NO_CONTENT,
        )
