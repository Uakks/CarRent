from rest_framework.routers import SimpleRouter

from .otp_views import OTPViewSet
from .views import UserViewSet

router = SimpleRouter()
router.register('users', UserViewSet, basename='user')
router.register('users/otp', OTPViewSet, basename='user-otp')
urlpatterns = router.urls
