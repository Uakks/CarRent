from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import RentalOrderViewSet

router = DefaultRouter(trailing_slash=False)
router.register("orders", RentalOrderViewSet, basename="order")

urlpatterns = [
    path("v1/", include(router.urls)),
]
