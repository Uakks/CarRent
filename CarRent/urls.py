from django.conf import settings 
from django.conf.urls.static import static
from django.contrib import admin 
from django.urls import include, path 
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView, TokenVerifyView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/token/", TokenObtainPairView.as_view(), name = "token_obtain_pair"),
    path("api/token/refresh/", TokenRefreshView.as_view(), name = "token_refresh"),
    path("api/token/verify/", TokenVerifyView.as_view(), name = "token_verify"),
    path("api/users/v1/", include("apps.users.urls")),
    path("api/orders/v1/", include("apps.orders.urls")),
    path("api/reviews/v1/", include("apps.reviews.urls")),
    path("api/payments/v1/", include("apps.payments.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    