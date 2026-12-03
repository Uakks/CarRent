from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import Payment
from .serializers import PaymentSerializer


class PaymentViewSet(viewsets.ModelViewSet):
    queryset = Payment.objects.filter(deleted_at__isnull=True)
    serializer_class = PaymentSerializer
    permission_classes = [AllowAny]
    lookup_value_regex = r"[0-9a-fA-F]{32}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"

    @action(detail=True, methods=["post"], url_path="pay")
    def pay(self, request, pk=None):
        payment = self.get_object()
        if not payment.mark_as_paid():
            payment.refresh_from_db(fields=["status"])
            detail = (
                "Payment has already been completed."
                if payment.is_paid
                else "Only a pending payment can be completed."
            )
            return Response(
                {"detail": detail}, status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            {
                "detail": "Payment completed successfully.",
                "payment": self.get_serializer(payment).data,
            }
        )
