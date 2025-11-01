from rest_framework import generics, permissions
from rest_framework.exceptions import NotFound, ValidationError, PermissionDenied
from rest_framework.generics import RetrieveUpdateAPIView
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from stores.models import Store
from .models import Post, Comment, PostGallery, Category, Tag
from .serializers import (
    PostSerializer,
    CommentSerializer,
    PostGallerySerializer,
    CategorySerializer,
    TagSerializer
)
from .utils import assign_images_to_post


class StorePostListView(generics.ListCreateAPIView):
    serializer_class = PostSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_store(self):
        store_slug = self.kwargs.get('store_slug')
        try:
            return Store.objects.get(slug=store_slug)
        except Store.DoesNotExist:
            raise NotFound('Sklep nie istnieje.')

    def get_queryset(self):
        return Post.objects.filter(store=self.get_store()).order_by('-created_at')

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['store'] = self.get_store()
        return context

    def perform_create(self, serializer):
        serializer.save(author=self.request.user, store=self.get_store())


class StorePostDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PostSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get_store(self):
        store_slug = self.kwargs.get('store_slug')
        try:
            return Store.objects.get(slug=store_slug)
        except Store.DoesNotExist:
            raise NotFound('Sklep nie istnieje.')

    def get_queryset(self):
        return Post.objects.filter(store=self.get_store())

    def perform_update(self, serializer):
        # Można dodać: if self.request.user != serializer.instance.author: raise PermissionDenied
        serializer.save()

    def perform_destroy(self, instance):
        instance.delete()


class StorePostCommentCreateView(generics.CreateAPIView):
    serializer_class = CommentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        post_id = self.kwargs.get('post_id')
        try:
            post = Post.objects.get(id=post_id)
        except Post.DoesNotExist:
            raise ValidationError({'post': 'Post does not exist.'})
        serializer.save(author=self.request.user, post=post)


# KATEGORIE I TAGI (globalne)
class CategoryListView(generics.ListAPIView):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [permissions.AllowAny]


class TagListView(generics.ListAPIView):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    permission_classes = [permissions.AllowAny]


# GALERIA DO POSTÓW
class PostGalleryView(generics.ListCreateAPIView):
    queryset = PostGallery.objects.all()
    serializer_class = PostGallerySerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def perform_create(self, serializer):
        post_id = self.request.data.get('post')
        if not post_id:
            raise ValidationError({'post': 'Pole "post" jest wymagane.'})
        try:
            post = Post.objects.get(id=post_id)
        except Post.DoesNotExist:
            raise ValidationError({'post': 'Post nie istnieje.'})
        serializer.save(post=post)


class StoreBlogCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            store = Store.objects.get(owner=request.user)
        except Store.DoesNotExist:
            return Response({"error": "Nie znaleziono sklepu dla tego użytkownika."}, status=400)

        serializer = PostSerializer(data=request.data, context={'request': request, 'store': store})
        if serializer.is_valid():
            post = serializer.save()
            assign_images_to_post(post)
            return Response(serializer.data, status=201)
        return Response(serializer.errors, status=400)


class StoreBlogUpdateView(RetrieveUpdateAPIView):
    serializer_class = PostSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Ograniczamy do postów autora sklepu
        return Post.objects.filter(store__owner=self.request.user)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['request'] = self.request
        context['store'] = self.request.user.store  # zakładamy OneToOne
        return context


class StoreBlogPostListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PostSerializer

    def get_queryset(self):
        return Post.objects.filter(store__owner=self.request.user).order_by('-created_at')


class StoreBlogPostUpdateDeleteView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PostSerializer

    def get_queryset(self):
        return Post.objects.filter(store__owner=self.request.user)


class StorePostGalleryCreateView(generics.CreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PostGallerySerializer

    def perform_create(self, serializer):
        post_id = self.request.data.get('post')
        if not post_id:
            raise ValidationError({'post': 'Post ID is required'})
        post = Post.objects.get(id=post_id, store__owner=self.request.user)
        serializer.save(post=post)


class StorePostCommentsListView(generics.ListAPIView):
    serializer_class = CommentSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        post_id = self.kwargs.get('post_id')
        try:
            store = Store.objects.get(owner=self.request.user)
        except Store.DoesNotExist:
            raise PermissionDenied("Nie masz sklepu przypisanego do konta")

        return Comment.objects.filter(post__id=post_id, post__store=store).order_by('-created_at')


class StorePostCommentDeleteView(generics.DestroyAPIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, *args, **kwargs):
        comment_id = kwargs.get('comment_id')
        try:
            comment = Comment.objects.get(id=comment_id, post__store__owner=request.user)
            comment.delete()
            return Response({"success": "Komentarz usunięty"})
        except Comment.DoesNotExist:
            return Response({"error": "Nie znaleziono komentarza lub brak dostępu"}, status=404)


class PostCommentListView(generics.ListAPIView):
    serializer_class = CommentSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        post_id = self.kwargs.get('post_id')
        return Comment.objects.filter(post__id=post_id).order_by('-created_at')