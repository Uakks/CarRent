from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import (
    HTTP_200_OK,
    HTTP_201_CREATED,
    HTTP_204_NO_CONTENT,
    HTTP_400_BAD_REQUEST,
)
from rest_framework.viewsets import ViewSet

from apps.abstracts.decorators import (
    find_queryset_object_by_query_pk,
    validate_serializer_data,
)
from apps.abstracts.mixins import DRFResponseMixin
from apps.abstracts.paginators import CustomCursorPagination
from apps.payments.models import Payment, Refund
from apps.payments.permissions import IsPaymentOwnerOrAdmin, IsRefundOwnerOrAdmin
from apps.payments.serializers import (
    PaymentBaseSerializer,
    PaymentCreateSerializer,
    PaymentDetailSerializer,
    PaymentListSerializer,
    RefundBaseSerializer,
    RefundCreateSerializer,
    RefundDetailSerializer,
    RefundListSerializer,
    validate_payment_terms,
)


class PaymentViewSet(DRFResponseMixin, ViewSet):
    """Pure ViewSet for managing payments with owner-level permissions."""

    queryset = Payment.objects.select_related("order", "order__renter", "order__car")
    serializer_class = PaymentBaseSerializer
    permission_classes = (IsAuthenticated, IsPaymentOwnerOrAdmin)

    def list(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Return paginated payments belonging to the authenticated user."""
        payments = self.queryset.filter(deleted_at__isnull=True)
        if not (request.user.is_staff or request.user.is_superuser):
            payments = payments.filter(
                Q(order__renter=request.user) | Q(order__car__owner=request.user)
            )

        status_filter = request.query_params.get("status")
        if status_filter:
            payments = payments.filter(status=status_filter)

        order_filter = request.query_params.get("order")
        if order_filter:
            payments = payments.filter(order_id=order_filter)

        return self.get_drf_response(
            request=request,
            data=payments,
            serializer_class=PaymentListSerializer,
            many=True,
            paginator=CustomCursorPagination(),
        )

    @validate_serializer_data(serializer_class=PaymentCreateSerializer)
    def create(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Create a pending payment for the user's rental order."""
        serializer: PaymentCreateSerializer = kwargs["serializer"]
        payment: Payment = serializer.save()
        return self.get_drf_response(
            request=request,
            data=payment,
            serializer_class=PaymentDetailSerializer,
            status_code=HTTP_201_CREATED,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Payment")
    def retrieve(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Retrieve a single payment (owner or admin only)."""
        payment: Payment = kwargs["object"]
        self.check_object_permissions(request, payment)
        return self.get_drf_response(
            request=request,
            data=payment,
            serializer_class=PaymentDetailSerializer,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Payment")
    def destroy(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Soft delete a non-paid payment (owner or admin only)."""
        payment: Payment = kwargs["object"]
        self.check_object_permissions(request, payment)
        if payment.is_paid:
            return DRFResponse(
                data={"detail": gettext("Paid payments cannot be deleted.")},
                status=HTTP_400_BAD_REQUEST,
            )
        payment.delete()
        return DRFResponse(status=HTTP_204_NO_CONTENT)

    @action(methods=("POST",), detail=True, url_path="pay", url_name="pay")
    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Payment")
    def pay(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Mark a pending payment as paid and confirm the associated rental order."""
        payment: Payment = kwargs["object"]
        self.check_object_permissions(request, payment)

        if payment.is_paid:
            return DRFResponse(
                data={"detail": gettext("Payment has already been completed.")},
                status=HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            order = payment.order
            if not order.mark_confirmed():
                raise ValidationError({"order": gettext("This order can no longer be paid.")})

            payment.refresh_from_db(from_queryset=Payment.objects.select_for_update())
            order.refresh_from_db(fields=["total_amount", "currency"])
            validate_payment_terms(order, payment.amount, payment.currency)
            if not payment.mark_as_paid():
                raise ValidationError({"detail": gettext("Only a pending payment can be completed.")})

        serializer = PaymentDetailSerializer(payment, context={"request": request})
        return DRFResponse(
            data={
                "detail": gettext("Payment completed successfully."),
                "payment": serializer.data,
            },
            status=HTTP_200_OK,
        )


class RefundViewSet(DRFResponseMixin, ViewSet):
    """Pure ViewSet for managing refunds with owner-level permissions."""

    queryset = Refund.objects.select_related("payment", "payment__order")
    serializer_class = RefundBaseSerializer
    permission_classes = (IsAuthenticated, IsRefundOwnerOrAdmin)

    def list(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Return paginated refunds belonging to the authenticated user."""
        refunds = self.queryset.filter(deleted_at__isnull=True)
        if not (request.user.is_staff or request.user.is_superuser):
            refunds = refunds.filter(payment__order__renter=request.user)

        payment_filter = request.query_params.get("payment")
        if payment_filter:
            refunds = refunds.filter(payment_id=payment_filter)

        return self.get_drf_response(
            request=request,
            data=refunds,
            serializer_class=RefundListSerializer,
            many=True,
            paginator=CustomCursorPagination(),
        )

    @validate_serializer_data(serializer_class=RefundCreateSerializer)
    def create(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Request a refund for a paid payment."""
        serializer: RefundCreateSerializer = kwargs["serializer"]
        refund: Refund = serializer.save()
        return self.get_drf_response(
            request=request,
            data=refund,
            serializer_class=RefundDetailSerializer,
            status_code=HTTP_201_CREATED,
        )

    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Refund")
    def retrieve(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Retrieve a single refund (owner or admin only)."""
        refund: Refund = kwargs["object"]
        self.check_object_permissions(request, refund)
        return self.get_drf_response(
            request=request,
            data=refund,
            serializer_class=RefundDetailSerializer,
        )

    @action(methods=("POST",), detail=True, url_path="cancel", url_name="cancel")
    @find_queryset_object_by_query_pk(queryset=queryset, entity_name="Refund")
    def cancel(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Cancel a pending refund (owner or admin only)."""
        refund: Refund = kwargs["object"]
        self.check_object_permissions(request, refund)
        if refund.status != Refund.Status.PENDING:
            return DRFResponse(
                data={"detail": gettext("Only a pending refund can be cancelled.")},
                status=HTTP_400_BAD_REQUEST,
            )
        refund.status = Refund.Status.CANCELLED
        refund.save(update_fields=["status", "updated_at"])
        return self.get_drf_response(
            request=request,
            data=refund,
            serializer_class=RefundDetailSerializer,
        )
