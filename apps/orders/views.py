from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _, gettext_lazy
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.viewsets import ViewSet

from apps.abstracts.decorators import (
    find_queryset_object_by_query_pk,
    throttle,
    validate_serializer_data,
)
from apps.abstracts.mixins import DRFResponseMixin
from apps.abstracts.paginators import CustomPageNumberPagination

from .models import RentalOrder
from .permissions import IsOrderCarOwner, IsOrderParticipant
from .serializers import (
    RentalOrderCreateSerializer,
    RentalOrderDetailSerializer,
    RentalOrderFilterSerializer,
    RentalOrderListSerializer,
)
from .tasks import publish_order_event

ORDERS = RentalOrder.objects.filter(deleted_at__isnull=True).select_related(
    "car__model__brand", "review"
)
ORDER = gettext_lazy("Order")
Status = RentalOrder.Status


class RentalOrderViewSet(DRFResponseMixin, ViewSet):
    object_permissions = {
        "retrieve": IsOrderParticipant,
        "cancel": IsOrderParticipant,
        "start": IsOrderCarOwner,
        "complete": IsOrderCarOwner,
    }

    def get_permissions(self) -> list[BasePermission]:
        extra = self.object_permissions.get(self.action)
        return [IsAuthenticated()] + ([extra()] if extra else [])

    @validate_serializer_data(RentalOrderFilterSerializer)
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        filters, user = kwargs["validated_data"], request.user
        queryset = ORDERS.all()
        if filters.get("role") == "renter":
            queryset = queryset.filter(renter=user)
        elif filters.get("role") == "owner":
            queryset = queryset.filter(car__owner=user)
        elif not user.is_superuser:
            queryset = queryset.filter(Q(renter=user) | Q(car__owner=user))
        if filters.get("status"):
            queryset = queryset.filter(status__in=filters["status"])
        if filters.get("car"):
            queryset = queryset.filter(car_id=filters["car"])
        return self.get_drf_response(
            request,
            queryset.order_by("-created_at", "id"),
            RentalOrderListSerializer,
            many=True,
            paginator=CustomPageNumberPagination(),
        )

    @find_queryset_object_by_query_pk(ORDERS, ORDER)
    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        order = kwargs["object"]
        self.check_object_permissions(request, order)
        return self.get_drf_response(request, order, RentalOrderDetailSerializer)

    @throttle(rate="10/m")
    @validate_serializer_data(RentalOrderCreateSerializer)
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        order = kwargs["serializer"].save()
        transaction.on_commit(
            lambda: publish_order_event.delay(str(order.pk), order.status), robust=True
        )
        return self.get_drf_response(
            request, order, RentalOrderDetailSerializer, status_code=201
        )

    def _transition(
        self,
        request: Request,
        order: RentalOrder,
        target: str,
        allowed_from: tuple[str, ...],
    ) -> Response:
        self.check_object_permissions(request, order)
        if not order.transition(target, allowed_from):
            order.refresh_from_db(fields=["status"])
            return Response(
                {
                    "details": [
                        _('Cannot change the order from "%(old)s" to "%(new)s".')
                        % {
                            "old": order.get_status_display(),
                            "new": Status(target).label,
                        }
                    ]
                },
                status=400,
            )
        transaction.on_commit(
            lambda: publish_order_event.delay(str(order.pk), target), robust=True
        )
        return self.get_drf_response(request, order, RentalOrderDetailSerializer)

    @action(detail=True, methods=["post"])
    @throttle(rate="20/m")
    @find_queryset_object_by_query_pk(ORDERS, ORDER)
    def cancel(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return self._transition(
            request,
            kwargs["object"],
            Status.CANCELLED,
            (Status.PENDING, Status.CONFIRMED),
        )

    @action(detail=True, methods=["post"])
    @throttle(rate="20/m")
    @find_queryset_object_by_query_pk(ORDERS, ORDER)
    def start(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return self._transition(
            request, kwargs["object"], Status.ACTIVE, (Status.CONFIRMED,)
        )

    @action(detail=True, methods=["post"])
    @throttle(rate="20/m")
    @find_queryset_object_by_query_pk(ORDERS, ORDER)
    def complete(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return self._transition(
            request, kwargs["object"], Status.COMPLETED, (Status.ACTIVE,)
        )
