# Django modules
from django.urls import (
    include,
    path,
)

# Django REST Framework
from rest_framework.routers import DefaultRouter

# Project modules
from apps.favourites.views import FavouriteViewSet


router: DefaultRouter = DefaultRouter(
    trailing_slash=False
)

router.register(
    prefix="favourites",
    viewset=FavouriteViewSet,
    basename="favourite",
)

urlpatterns = [
    path("v1/", include(router.urls)),
]
