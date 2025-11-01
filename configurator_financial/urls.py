from django.urls import path
from configurator_financial.views import FinancialOverviewAPIView, UpdateFinancialRecordAPIView, UpdateGlobalMarginAPIView, \
    FinancialProductDetailAPIView, ValidateNetGrossPriceAPIView

urlpatterns = [
    path('configurator_financial/overview/', FinancialOverviewAPIView.as_view(), name='configurator_financial-overview'),
    path('configurator_financial/record/<int:record_id>/update/', UpdateFinancialRecordAPIView.as_view(),
         name='update-configurator_financial-record'),
    path('configurator_financial/product/<int:product_id>/global-margin/', UpdateGlobalMarginAPIView.as_view(),
         name='update-global-margin'),
    path('configurator_financial/product/<int:product_id>/', FinancialProductDetailAPIView.as_view(),
         name='configurator_financial-product-detail'),
    path('configurator_products/<int:product_id>/validate-price/', ValidateNetGrossPriceAPIView.as_view(), name='validate-price'),
]
