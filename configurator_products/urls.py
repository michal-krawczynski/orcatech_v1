from django.urls import path

from configurator_product_orders.views import ProductDetailView
from .views import ProductListAPIView, CreateProductConfigurationAPIView, \
    CreateDynamicOrderAPIView, NextStepAPIView, CreateProductAPIView, ProductConfigurationAPIView, PreviousStepAPIView, \
    FetchConfigurationDetailsAPIView, ProductConfigurationStepsAPIView, ProductConfigAPIView, \
    ConfiguratorProductListAPIView, ValidatePriceAPIView

urlpatterns = [
    path('configurator_products/', ProductListAPIView.as_view(), name='product-list'),
    path('configurator_products/<int:product_id>/', ProductConfigurationAPIView.as_view(),
         name='product-configuration'),
    # path('configurator_products/configurations/', ProductConfigurationsAPIView.as_view(), name='product_configurations'),
    path('dynamic-orders/create/', CreateDynamicOrderAPIView.as_view(), name='create_dynamic_order'),
    path('configurator_products/<int:product_id>/configuration/next_step/', NextStepAPIView.as_view(),
         name='next-step'),
    path('configurator_products/create/', CreateProductAPIView.as_view(), name='create-product'),
    path('configurator_products/configuration/create/', CreateProductConfigurationAPIView.as_view(),
         name='create-product-configuration'),
    path('product/<int:product_id>/', ProductDetailView.as_view(), name='product-detail'),
    path('configurator_products/<int:product_id>/configuration/previous_step/', PreviousStepAPIView.as_view(),
         name='product-detail'),
    path('configuration-details/', FetchConfigurationDetailsAPIView.as_view(), name='product-configuration-details'),
    path('configurator_products/<int:product_id>/steps/', ProductConfigurationStepsAPIView.as_view(),
         name='product-configuration-steps'),
    # Endpoint zwracający/metadanych config w ProductTypeConfig
    path('configurator_products/config/<int:product_id>/', ProductConfigAPIView.as_view(), name='product_type_config'),
    path('configurator-products/products-list/', ConfiguratorProductListAPIView.as_view(),
         name='configurator-product-list'),
    path('validate-price/', ValidatePriceAPIView.as_view(), name='validate-price'),
]
