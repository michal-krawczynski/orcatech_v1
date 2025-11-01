from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from django.db.models import Q
from .models import Category, Thread, Post
from .serializers import (
    CategorySerializer,
    ThreadSerializer,
    ThreadDetailSerializer,
    PostSerializer
)

class CategoryListAPIView(generics.ListAPIView):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer

class CategoryDetailAPIView(generics.RetrieveAPIView):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        data = CategorySerializer(instance).data
        # Dołączamy wątki przypisane do kategorii
        threads = instance.forum_threads.all().order_by('-created_at')
        data['threads'] = ThreadSerializer(threads, many=True).data
        return Response(data)

class ThreadListCreateAPIView(generics.ListCreateAPIView):
    queryset = Thread.objects.all().order_by('-created_at')
    serializer_class = ThreadSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)

class ThreadDetailAPIView(generics.RetrieveAPIView):
    queryset = Thread.objects.all()
    serializer_class = ThreadDetailSerializer

class PostCreateAPIView(generics.CreateAPIView):
    queryset = Post.objects.all()
    serializer_class = PostSerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)

class SearchAPIView(APIView):
    """
    Endpoint wyszukiwania wątków (po tytule) oraz postów (po treści).
    Parametr 'q' przekazywany jest jako query parameter.
    """
    def get(self, request):
        query = request.query_params.get('q', '')
        threads = Thread.objects.filter(title__icontains=query)
        posts = Post.objects.filter(content__icontains=query)
        thread_data = ThreadSerializer(threads, many=True).data
        post_data = PostSerializer(posts, many=True).data
        return Response({
            'threads': thread_data,
            'posts': post_data
        })

class LatestPostsAPIView(generics.ListAPIView):
    serializer_class = PostSerializer

    def get_queryset(self):
        # Zwracamy 10 najnowszych postów, posortowanych malejąco po dacie utworzenia
        return Post.objects.all().order_by('-created_at')[:10]