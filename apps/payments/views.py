from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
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
    PaymentFilterSerializer,
    PaymentListSerializer,
    RefundBaseSerializer,
    RefundCreateSerializer,
    RefundDetailSerializer,
    RefundFilterSerializer,
    RefundListSerializer,
    validate_payment_terms,
)
from apps.payments.tasks import process_refund


class PaymentViewSet(DRFResponseMixin, ViewSet):
    """Pure ViewSet for managing payments with owner-level permissions."""

    queryset = Payment.objects.select_related("order", "order__renter", "order__car")
    serializer_class = PaymentBaseSerializer
    permission_classes = (IsAuthenticated, IsPaymentOwnerOrAdmin)

    @validate_serializer_data(PaymentFilterSerializer)
    def list(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Return paginated payments belonging to the authenticated user."""
        payments = self.queryset.filter(deleted_at__isnull=True)
        if not (request.user.is_staff or request.user.is_superuser):
            payments = payments.filter(
                Q(order__renter=request.user) | Q(order__car__owner=request.user)
            )

        payments = payments.filter(**kwargs["validated_data"])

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
                raise ValidationError(
                    {"order": gettext("This order can no longer be paid.")}
                )

            payment.refresh_from_db(from_queryset=Payment.objects.select_for_update())
            order.refresh_from_db(fields=["total_amount", "currency"])
            validate_payment_terms(order, payment.amount, payment.currency)
            if not payment.mark_as_paid():
                raise ValidationError(
                    {"detail": gettext("Only a pending payment can be completed.")}
                )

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

    @validate_serializer_data(RefundFilterSerializer)
    def list(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Return paginated refunds belonging to the authenticated user."""
        refunds = self.queryset.filter(deleted_at__isnull=True)
        if not (request.user.is_staff or request.user.is_superuser):
            refunds = refunds.filter(payment__order__renter=request.user)

        refunds = refunds.filter(**kwargs["validated_data"])

        return self.get_drf_response(
            request=request,
            data=refunds,
            serializer_class=RefundListSerializer,
            many=True,
            paginator=CustomCursorPagination(),
        )

    @transaction.atomic
    @validate_serializer_data(serializer_class=RefundCreateSerializer)
    def create(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        """Request a refund for a paid payment."""
        serializer: RefundCreateSerializer = kwargs["serializer"]
        refund: Refund = serializer.save()
        transaction.on_commit(
            lambda: process_refund.apply_async(args=(str(refund.pk),), countdown=60),
            robust=True,
        )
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
        if not Refund.objects.filter(
            pk=refund.pk, deleted_at__isnull=True, status=Refund.Status.PENDING
        ).update(status=Refund.Status.CANCELLED, updated_at=timezone.now()):
            return DRFResponse(
                data={"detail": gettext("Only a pending refund can be cancelled.")},
                status=HTTP_400_BAD_REQUEST,
            )
        refund.refresh_from_db(fields=["status", "updated_at"])
        return self.get_drf_response(
            request=request,
            data=refund,
            serializer_class=RefundDetailSerializer,
        )
