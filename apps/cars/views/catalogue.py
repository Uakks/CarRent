# Python modules
from typing import (
    Any,
    Optional,
    Type,
)

# Django modules
from django.db import transaction
from django.db.models import (
    Model,
    Q,
    QuerySet,
)
from django.utils.translation import gettext as _

# Django REST Framework
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.serializers import Serializer
from rest_framework.status import (
    HTTP_201_CREATED,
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
from apps.cars.models import (
    Brand,
    CarModel,
    City,
)
from apps.cars.permissions import IsStaffOrReadOnly
from apps.cars.serializers.catalogue import (
    BrandBaseSerializer,
    BrandCreateSerializer,
    BrandListSerializer,
    CarModelBaseSerializer,
    CarModelCreateSerializer,
    CarModelFiltersSerializer,
    CarModelListSerializer,
    CatalogueFiltersSerializer,
    CityBaseSerializer,
    CityCreateSerializer,
    CityListSerializer,
)
from apps.cars.services import invalidate_list_cache


class CatalogueViewSetMixin(DRFResponseMixin):
    """
    Common logic of catalogue references (brands, car models, cities):
    everyone can read, only staff can create, update and delete.
    """

    permission_classes = (IsStaffOrReadOnly,)
    list_serializer_class: Type[Serializer]
    search_fields: tuple[str, ...] = ()
    ordering: tuple[str, ...] = ()

    def get_in_use_error(self, obj: Model) -> Optional[str]:
        """Return error message if the object is used and can't be deleted."""
        return None

    def filter_queryset(self, queryset: QuerySet, filters: dict[str, Any]) -> QuerySet:
        """Apply ?search= to the search_fields."""
        search: Optional[str] = filters.get("search")
        if search:
            condition: Q = Q()
            field: str
            for field in self.search_fields:
                condition |= Q(**{f"{field}__icontains": search})
            queryset = queryset.filter(condition)
        return queryset

    def list_objects(self, request: DRFRequest, filters: dict[str, Any]) -> DRFResponse:
        """Paginated list of not deleted objects."""
        objects: QuerySet = self.filter_queryset(
            queryset=self.queryset.filter(deleted_at__isnull=True),
            filters=filters,
        ).order_by(*self.ordering, "id")
        return self.get_drf_response(
            request=request,
            data=objects,
            serializer_class=self.list_serializer_class,
            many=True,
            paginator=CustomPageNumberPagination(),
        )

    def create_object(self, request: DRFRequest, serializer: Serializer) -> DRFResponse:
        """Save the new object; car cards show catalogue names, so the cars cache is reset."""
        with transaction.atomic():
            obj: Model = serializer.save()
            transaction.on_commit(invalidate_list_cache)
        return self.get_drf_response(
            request=request,
            data=obj,
            serializer_class=self.list_serializer_class,
            status_code=HTTP_201_CREATED,
        )

    def update_object(self, request: DRFRequest, serializer: Serializer) -> DRFResponse:
        """Save the changes and reset the cars list cache."""
        with transaction.atomic():
            obj: Model = serializer.save()
            transaction.on_commit(invalidate_list_cache)
        return self.get_drf_response(
            request=request,
            data=obj,
            serializer_class=self.list_serializer_class,
        )

    def destroy_object(self, obj: Model) -> DRFResponse:
        """Soft delete the object if nothing uses it."""
        error: Optional[str] = self.get_in_use_error(obj)
        if error:
            return DRFResponse(
                data={"details": [error]},
                status=HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            obj.delete()
            transaction.on_commit(invalidate_list_cache)
        return DRFResponse(
            status=HTTP_204_NO_CONTENT,
        )


class BrandViewSet(CatalogueViewSetMixin, ViewSet):
    """
    ViewSet for handling Brand endpoints.
    """

    queryset = Brand.objects.all()
    serializer_class = BrandBaseSerializer
    list_serializer_class = BrandListSerializer
    search_fields = ("name",)
    ordering = ("name",)

    def get_in_use_error(self, obj: Brand) -> Optional[str]:
        """A brand with car models can't be deleted."""
        if obj.car_models.filter(deleted_at__isnull=True).exists():
            return _("This brand has car models.")
        return None

    @validate_serializer_data(serializer_class=CatalogueFiltersSerializer)
    def list(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to list brands (?search=).

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                A paginated list of brands.
        """
        return self.list_objects(request=request, filters=kwargs["validated_data"])

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Brand")
    def retrieve(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle GET requests to retrieve a brand by ID."""
        return self.get_drf_response(
            request=request,
            data=kwargs["object"],
            serializer_class=self.list_serializer_class,
        )

    @validate_serializer_data(serializer_class=BrandCreateSerializer)
    def create(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle POST requests to create a brand (staff only)."""
        return self.create_object(request=request, serializer=kwargs["serializer"])

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Brand")
    @validate_serializer_data(serializer_class=BrandCreateSerializer)
    def partial_update(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle PATCH requests to rename a brand (staff only)."""
        return self.update_object(request=request, serializer=kwargs["serializer"])

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Brand")
    def destroy(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle DELETE requests to soft delete a brand without car models (staff only)."""
        return self.destroy_object(kwargs["object"])


class CarModelViewSet(CatalogueViewSetMixin, ViewSet):
    """
    ViewSet for handling CarModel endpoints.
    """

    queryset = CarModel.objects.select_related("brand")
    serializer_class = CarModelBaseSerializer
    list_serializer_class = CarModelListSerializer
    search_fields = ("name", "brand__name")
    ordering = ("brand__name", "name")

    def filter_queryset(self, queryset: QuerySet, filters: dict[str, Any]) -> QuerySet:
        """Apply ?brand= and ?search= filters."""
        if "brand" in filters:
            queryset = queryset.filter(brand_id=filters["brand"])
        return super().filter_queryset(queryset=queryset, filters=filters)

    def get_in_use_error(self, obj: CarModel) -> Optional[str]:
        """A car model used by cars can't be deleted."""
        if obj.cars.filter(deleted_at__isnull=True).exists():
            return _("This car model is used by cars.")
        return None

    @validate_serializer_data(serializer_class=CarModelFiltersSerializer)
    def list(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to list car models (?brand=, ?search=).

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                A paginated list of car models.
        """
        return self.list_objects(request=request, filters=kwargs["validated_data"])

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Car model")
    def retrieve(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle GET requests to retrieve a car model by ID."""
        return self.get_drf_response(
            request=request,
            data=kwargs["object"],
            serializer_class=self.list_serializer_class,
        )

    @validate_serializer_data(serializer_class=CarModelCreateSerializer)
    def create(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle POST requests to create a car model (staff only)."""
        return self.create_object(request=request, serializer=kwargs["serializer"])

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Car model")
    @validate_serializer_data(serializer_class=CarModelCreateSerializer)
    def partial_update(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle PATCH requests to update a car model (staff only)."""
        return self.update_object(request=request, serializer=kwargs["serializer"])

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Car model")
    def destroy(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle DELETE requests to soft delete a car model not used by cars (staff only)."""
        return self.destroy_object(kwargs["object"])


class CityViewSet(CatalogueViewSetMixin, ViewSet):
    """
    ViewSet for handling City endpoints.
    """

    queryset = City.objects.all()
    serializer_class = CityBaseSerializer
    list_serializer_class = CityListSerializer
    search_fields = ("slug", "name_en", "name_ru", "name_kk")
    ordering = ("name_en",)

    def get_in_use_error(self, obj: City) -> Optional[str]:
        """A city with cars can't be deleted."""
        if obj.cars.filter(deleted_at__isnull=True).exists():
            return _("This city has cars.")
        return None

    @validate_serializer_data(serializer_class=CatalogueFiltersSerializer)
    def list(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """
        Handle GET requests to list cities (?search= in any language).

        Parameters:
            request: DRFRequest
                The request object.
            *args: list
                Additional positional arguments.
            **kwargs: dict
                Additional keyword arguments.

        Returns:
            DRFResponse
                A paginated list of cities.
        """
        return self.list_objects(request=request, filters=kwargs["validated_data"])

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="City")
    def retrieve(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle GET requests to retrieve a city by ID."""
        return self.get_drf_response(
            request=request,
            data=kwargs["object"],
            serializer_class=self.list_serializer_class,
        )

    @validate_serializer_data(serializer_class=CityCreateSerializer)
    def create(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle POST requests to create a city (staff only)."""
        return self.create_object(request=request, serializer=kwargs["serializer"])

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="City")
    @validate_serializer_data(serializer_class=CityCreateSerializer)
    def partial_update(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle PATCH requests to update a city (staff only)."""
        return self.update_object(request=request, serializer=kwargs["serializer"])

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="City")
    def destroy(
        self, request: DRFRequest, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> DRFResponse:
        """Handle DELETE requests to soft delete a city without cars (staff only)."""
        return self.destroy_object(kwargs["object"])
