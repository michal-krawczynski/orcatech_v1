from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import CartViewSet, CartItemViewSet, CustomerViewSet, AddConfiguratorOrderToCartView

router = DefaultRouter()
router.register(r'cart', CartViewSet, basename='cart')
router.register(r'cart-items', CartItemViewSet, basename='cartitem')
router.register(r'customers', CustomerViewSet, basename='customer')

urlpatterns = [
    path('', include(router.urls)),
    path('cart/add-configurator/', AddConfiguratorOrderToCartView.as_view(), name='add-configurator-to-cart'),
]
