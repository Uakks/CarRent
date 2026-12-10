from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.categories.views import CategoryViewSet


router = DefaultRouter(trailing_slash=False)
router.register(prefix="categories", viewset=CategoryViewSet, basename="category")

urlpatterns = [
    path("v1/", include(router.urls)),
]
