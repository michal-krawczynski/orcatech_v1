from django.urls import path

from configurator_products.views import ProductConfigurationAPIView
from .views import CreateOrderWithOptionsAPIView, CombinedOrderListView, ConfiguratorOrderDetailView, \
    UpdateOrderStatusAPIView, ConfiguratorOrderDetailView, CartOrderDetailAPIView, StoreOwnerOrderListAPIView, \
    StoreOwnerOrderDetailAPIView, CartConfiguratorOrderDetailView

urlpatterns = [
    # Endpoint do tworzenia zamówienia z wybranymi opcjami
    path('orders/create/', CreateOrderWithOptionsAPIView.as_view(), name='create_order'),

    # Endpoint do pobierania konfiguracji produktu
    path('configurator_products/<int:product_id>/configuration/', ProductConfigurationAPIView.as_view(),
         name='product_configuration'),
    path('orders/', CombinedOrderListView.as_view(), name='combined-order-list'),
    path('orders/<int:order_id>/', ConfiguratorOrderDetailView.as_view(), name='order-detail'),
    path('orders/<int:order_id>/update-status/', UpdateOrderStatusAPIView.as_view(), name='update-order-status'),
    path('order/<int:order_id>/', ConfiguratorOrderDetailView.as_view(), name='configurator-order-detail'),
    path("cart/order/<int:order_id>/", CartOrderDetailAPIView.as_view()),
    path("store/orders/", StoreOwnerOrderListAPIView.as_view()),
    path("store/orders/<int:order_id>/", StoreOwnerOrderDetailAPIView.as_view()),
    path(
        'configurator-orders/<int:order_id>/cart-details/',
        CartConfiguratorOrderDetailView.as_view(),
        name='configurator-order-cart-details'
    ),
]
