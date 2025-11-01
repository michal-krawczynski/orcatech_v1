from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import ShippingMethodViewSet, ParcelLockerViewSet

router = DefaultRouter()
router.register(r'shipping-methods', ShippingMethodViewSet, basename='shippingmethod')
router.register(r'parcel-lockers', ParcelLockerViewSet, basename='parcellocker')

urlpatterns = [
    path('', include(router.urls)),
]
