# Django modules
from django.urls import (
    include,
    path,
)

# Django REST Framework
from rest_framework.routers import DefaultRouter

# Project modules
from apps.cars.views.cars import CarViewSet
from apps.cars.views.catalogue import (
    BrandViewSet,
    CarModelViewSet,
    CityViewSet,
)
from apps.cars.views.media import (
    AvailabilityBlockViewSet,
    CarPhotoViewSet,
)


router: DefaultRouter = DefaultRouter(
    trailing_slash=False
)

router.register(
    prefix="cars",
    viewset=CarViewSet,
    basename="car",
)
router.register(
    prefix="brands",
    viewset=BrandViewSet,
    basename="brand",
)
router.register(
    prefix="car-models",
    viewset=CarModelViewSet,
    basename="carmodel",
)
router.register(
    prefix="cities",
    viewset=CityViewSet,
    basename="city",
)
router.register(
    prefix="car-photos",
    viewset=CarPhotoViewSet,
    basename="carphoto",
)
router.register(
    prefix="availability-blocks",
    viewset=AvailabilityBlockViewSet,
    basename="availabilityblock",
)

urlpatterns = [
    path("v1/", include(router.urls)),
]
