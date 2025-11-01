from django.urls import path
from . import views
from .views import (
    PortfolioListView,
    PortfolioDetailView,
    PortfolioCreateView,
    GalleryImageCreateView, StorePortfolioListView, StorePortfolioDetailAPIView, StorePortfolioCreateView,
    PublicStorePortfolioDetailView, MyStorePortfolioListAPIView, MyStorePortfolioDetailAPIView
)

urlpatterns = [
    path('', PortfolioListView.as_view(), name='portfolio-list'),
    path('create/', PortfolioCreateView.as_view(), name='portfolio-create'),  # Nowy endpoint do tworzenia portfolio
    path('<int:pk>/', PortfolioDetailView.as_view(), name='portfolio-detail'),
    path('gallery/', GalleryImageCreateView.as_view(), name='portfolio-gallery-create'),
    # Endpoint do dodawania zdjęć galerii
    path('search/', views.search, name='search'),
    path('store/<str:slug>/', StorePortfolioListView.as_view()),
    # urls.py
    path('store/<str:slug>/portfolio/<int:pk>/', PublicStorePortfolioDetailView.as_view()),
    path(
        'store/<str:store_slug>/detail-portfolio/<int:pk>/',
        StorePortfolioDetailAPIView.as_view(),
        name='store-portfolio-detail'
    ),
    # urls.py
    path("my-store/add/", StorePortfolioCreateView.as_view(), name="store-portfolio-add"),
    path(
        'my-store/',
        MyStorePortfolioListAPIView.as_view(),
        name='my-store-portfolio-list'
    ),
    path(
        'my-store/<int:pk>/',
        MyStorePortfolioDetailAPIView.as_view(),
        name='my-store-portfolio-detail'
    ),

]
