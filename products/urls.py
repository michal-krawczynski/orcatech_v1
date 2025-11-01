from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import ProductViewSet, CategoryViewSet, ProductImageViewSet, StockUpdateAPIView, StockSearchAPIView, \
    ProductStockSummaryAPIView, StoreProductViewSet, StoreDetailAPIView, StoreCategoryListAPIView, ProductRatingAPIView, \
    StoreListForOwnerAPIView, StoreCreateAPIView, StoreDetailBySlugAPIView, StoreListAPIView, EditStoreAPIView, \
    TpayCategoryView, TpayCategoryDetailView, TpayLegalFormView

router = DefaultRouter()
router.register(r'products', ProductViewSet, basename='product')

router.register(r'products-categories', CategoryViewSet, basename='products-categories')
router.register(r'product-images', ProductImageViewSet, basename='product-images')
router.register(r'store', StoreProductViewSet, basename='store-product')

urlpatterns = [
    path('', include(router.urls)),
    path('update-stock/', StockUpdateAPIView.as_view(), name='update-stock'),
    path('search-stock/', StockSearchAPIView.as_view(), name='search-stock'),
    path('product-stock-summary/<int:product_id>/', ProductStockSummaryAPIView.as_view(), name='product-stock-summary'),

    path('store/<int:pk>/', StoreDetailAPIView.as_view(), name='store-detail'),
    # Endpoint do pobierania kategorii wykorzystywanych przez produkty w sklepie
    path('store/categories/', StoreCategoryListAPIView.as_view(), name='store-categories'),
    path('products/<int:pk>/rate/', ProductRatingAPIView.as_view(), name='product-rate'),
    path('my-stores/', StoreListForOwnerAPIView.as_view(), name='my-stores'),
    path('store-create/', StoreCreateAPIView.as_view(), name='store-create'),
    path('stores/<str:slug>/', StoreDetailBySlugAPIView.as_view(), name='store-detail-by-slug'),
    path('all-stores/', StoreListAPIView.as_view(), name='store-list'),
    path('store/<str:slug>/update/', EditStoreAPIView.as_view(), name='store-update'),
    path("tpay/categories/", TpayCategoryView.as_view(), name="tpay-categories"),
    path('tpay/categories/<int:category_id>/', TpayCategoryDetailView.as_view(), name='tpay-category-detail'),
    path('tpay/legal-forms/', TpayLegalFormView.as_view(), name='tpay-legal-forms'),
]

