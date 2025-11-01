from django.urls import path
from . import views
from .views import StoreBlogCreateView, StoreBlogUpdateView, StoreBlogPostListView, StoreBlogPostUpdateDeleteView, \
    StorePostGalleryCreateView, StorePostCommentsListView, StorePostCommentDeleteView, PostCommentListView

urlpatterns = [
    path('stores/<str:store_slug>/posts/', views.StorePostListView.as_view(), name='store-post-list'),
    path('stores/<str:store_slug>/blog/<int:pk>/', views.StorePostDetailView.as_view(), name='store-post-detail'),
    path('stores/<str:store_slug>/blog/<int:post_id>/comment/', views.StorePostCommentCreateView.as_view(),
         name='store-post-comment'),

    path('blog/categories/', views.CategoryListView.as_view(), name='blog-categories'),
    path('blog/tags/', views.TagListView.as_view(), name='blog-tags'),
    path('blog/gallery/', views.PostGalleryView.as_view(), name='blog-gallery'),
    path('my-store/add/', StoreBlogCreateView.as_view(), name='store-blog-create'),

    path('my-store/edit/<int:pk>/', StoreBlogUpdateView.as_view(), name='store-blog-edit'),
    path('my-store/posts/', StoreBlogPostListView.as_view()),
    path('my-store/posts/<int:pk>/', StoreBlogPostUpdateDeleteView.as_view()),
    path('my-store/gallery/', StorePostGalleryCreateView.as_view()),
    path('my-store/comments/<int:post_id>/', StorePostCommentsListView.as_view(), name='store-comments'),
    path('my-store/comments/<int:comment_id>/delete/', StorePostCommentDeleteView.as_view(),
         name='store-comment-delete'),
    path('posts/<int:post_id>/comments/', PostCommentListView.as_view(), name='post-comments'),

]
