from rest_framework.routers import DefaultRouter

from .views import ReviewViewSet

router = DefaultRouter(trailing_slash=False)
router.register("reviews", ReviewViewSet, basename="review")
urlpatterns = router.urls