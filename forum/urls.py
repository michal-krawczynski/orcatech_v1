from django.urls import path
from .views import (
    CategoryListAPIView,
    CategoryDetailAPIView,
    ThreadListCreateAPIView,
    ThreadDetailAPIView,
    PostCreateAPIView,
    SearchAPIView, LatestPostsAPIView
)

urlpatterns = [
    path('categories/', CategoryListAPIView.as_view(), name='category_list'),
    path('categories/<int:pk>/', CategoryDetailAPIView.as_view(), name='category_detail'),
    path('threads/', ThreadListCreateAPIView.as_view(), name='thread_list_create'),
    path('threads/<int:pk>/', ThreadDetailAPIView.as_view(), name='thread_detail'),
    path('posts/', PostCreateAPIView.as_view(), name='post_create'),
    path('search/', SearchAPIView.as_view(), name='search'),
    path('latest-posts/', LatestPostsAPIView.as_view(), name='latest_posts'),
]
