from django.urls import path, include
from rest_framework.routers import DefaultRouter

from orders.views import (
    CartViewSet,
    CartItemViewSet,
    CustomerViewSet,
    OrderViewSet,
    StoreOrderViewSet,
    ShippingMethodViewSet,
    ParcelLockerViewSet,
    PaymentMethodViewSet,
    AddConfiguratorOrderToCartView, OrderPaymentInitView, TpayCallbackView,
)
from orders.webhooks import tpay_marketplace_notify, FurgonetkaWebhookView

router = DefaultRouter()
router.register(r'cart', CartViewSet, basename='cart')
router.register(r'cart-items', CartItemViewSet, basename='cart-item')
router.register(r'customers', CustomerViewSet, basename='customer')
router.register(r'orders', OrderViewSet, basename='order')
router.register(r'store-orders', StoreOrderViewSet, basename='store-order')
router.register(r'shipping-methods', ShippingMethodViewSet, basename='shipping-method')
router.register(r'parcel-lockers', ParcelLockerViewSet, basename='parcel-locker')
router.register(r'payment-methods', PaymentMethodViewSet, basename='payment-method')

urlpatterns = [
    # Router-driven endpoints
    path('', include(router.urls)),

    # Custom endpoints
    path('cart/add-configurator-order/', AddConfiguratorOrderToCartView.as_view(), name='add-configurator-order'),
    path('orders/<int:pk>/pay/', OrderPaymentInitView.as_view(), name='order-pay'),
    path('payments/tpay/callback/', TpayCallbackView.as_view(), name='tpay-callback'),
    path("tpay/notify/", tpay_marketplace_notify, name="tpay_notify"),

]
