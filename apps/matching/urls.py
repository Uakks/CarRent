from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import MatchingPreferenceViewSet

router = DefaultRouter(trailing_slash=False)
router.register(
    "preferences", MatchingPreferenceViewSet, basename="matching-preference"
)

urlpatterns = [
    path("matching/v1/", include(router.urls)),
]
