from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.payments.views import PaymentViewSet, RefundViewSet


router = DefaultRouter(trailing_slash=False)
router.register(prefix="payments", viewset=PaymentViewSet, basename="payment")
router.register(prefix="refunds", viewset=RefundViewSet, basename="refund")

urlpatterns = [
    path("v1/", include(router.urls)),
]
