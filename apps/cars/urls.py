# Django modules
from django.urls import (
    include,
    path,
)

# Django REST Framework
from rest_framework.routers import DefaultRouter

# Project modules
from apps.cars.views.cars import CarViewSet


router: DefaultRouter = DefaultRouter(
    trailing_slash=False
)

router.register(
    prefix="cars",
    viewset=CarViewSet,
    basename="car",
)

urlpatterns = [
    path("v1/", include(router.urls)),
]
