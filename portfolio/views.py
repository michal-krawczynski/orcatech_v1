# views.py

from rest_framework import generics
from rest_framework.decorators import api_view
from rest_framework.generics import RetrieveUpdateDestroyAPIView
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.views import APIView

from blog.models import Post
from blog.serializers import PostSerializer
from stores.models import Store
from services.models import Service
from services.serializers import ServiceSerializer
from .models import Portfolio, GalleryImage
from .serializers import PortfolioSerializer, GalleryImageSerializer


# Widok dla listy projektów
class PortfolioListView(generics.ListAPIView):
    serializer_class = PortfolioSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = Portfolio.objects.all().order_by('-created_at')  # Najnowsze portfolio na początku
        limit = self.request.query_params.get('limit')
        if limit is not None:
            try:
                limit = int(limit)
                queryset = queryset[:limit]
            except ValueError:
                pass  # Możesz dodać obsługę błędu, jeśli limit nie jest liczbą
        return queryset


# Widok dla szczegółów projektu
class PortfolioDetailView(generics.RetrieveAPIView):
    queryset = Portfolio.objects.all()
    serializer_class = PortfolioSerializer
    permission_classes = [AllowAny]


# Widok do tworzenia nowego portfolio
class PortfolioCreateView(generics.CreateAPIView):
    queryset = Portfolio.objects.all()
    serializer_class = PortfolioSerializer
    permission_classes = [IsAuthenticated]

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)


# Widok do dodawania zdjęć do galerii portfolio
class GalleryImageCreateView(generics.CreateAPIView):
    queryset = GalleryImage.objects.all()
    serializer_class = GalleryImageSerializer
    permission_classes = [IsAuthenticated]

    def perform_create(self, serializer):
        portfolio_id = self.request.data.get('portfolio')
        if not portfolio_id:
            raise ValidationError({'portfolio': 'This field is required.'})
        try:
            portfolio = Portfolio.objects.get(id=portfolio_id)
        except Portfolio.DoesNotExist:
            raise ValidationError({'portfolio': 'Portfolio does not exist.'})
        serializer.save(portfolio=portfolio)


@api_view(['GET'])
def search(request):
    query = request.GET.get('q', '').strip()
    if not query:
        return Response([])

    # Wyszukiwanie w różnych modelach
    blog_results = Post.objects.filter(title__icontains=query) | Post.objects.filter(content__icontains=query)
    portfolio_results = Portfolio.objects.filter(title__icontains=query) | Portfolio.objects.filter(
        description__icontains=query)
    service_results = Service.objects.filter(name__icontains=query) | Service.objects.filter(
        description__icontains=query)

    # Serializowanie wyników
    blog_data = PostSerializer(blog_results, many=True).data
    portfolio_data = PortfolioSerializer(portfolio_results, many=True).data
    service_data = ServiceSerializer(service_results, many=True).data

    results = {
        'blogs': blog_data,
        'portfolios': portfolio_data,
        'services': service_data
    }

    return Response(results)


class StorePortfolioListView(generics.ListAPIView):
    serializer_class = PortfolioSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        slug = self.kwargs.get('slug')
        return Portfolio.objects.filter(store__slug=slug).order_by('-created_at')


class PublicStorePortfolioDetailView(generics.RetrieveAPIView):
    serializer_class = PortfolioSerializer

    def get_queryset(self):
        slug = self.kwargs.get('slug')
        return Portfolio.objects.filter(store__slug=slug)

class StorePortfolioDetailAPIView(RetrieveUpdateDestroyAPIView):
    """
    Pobiera / edytuje / usuwa projekt w portfolio sklepu.
    """
    serializer_class = PortfolioSerializer
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        slug = self.kwargs['store_slug']
        # Tylko właściciel sklepu może operować
        return Portfolio.objects.filter(store__slug=slug, store__owner=self.request.user)

    def perform_update(self, serializer):
        portfolio = serializer.save()
        # Obsłuż dodawanie nowych zdjęć galerii
        for f in self.request.FILES.getlist('gallery'):
            GalleryImage.objects.create(portfolio=portfolio, image=f)



class StorePortfolioCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            store = Store.objects.get(owner=request.user)
        except Store.DoesNotExist:
            return Response({"error": "Sklep nie istnieje."}, status=400)

        serializer = PortfolioSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(author=request.user, store=store)
            return Response(serializer.data, status=201)
        return Response(serializer.errors, status=400)


class MyStorePortfolioListAPIView(generics.ListAPIView):
    """
    Lista projektów portfolio sklepu aktualnie zalogowanego użytkownika.
    """
    serializer_class = PortfolioSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # upewniamy się, że user ma sklep
        store = getattr(self.request.user, 'store', None)
        if not store:
            raise PermissionDenied("Nie masz przypisanego sklepu.")
        return Portfolio.objects.filter(store=store).order_by('-created_at')


class MyStorePortfolioDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    """
    Pobierz / edytuj / usuń pojedynczy projekt portfolio sklepu właściciela.
    """
    serializer_class = PortfolioSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Pobierz sklep powiązany z zalogowanym użytkownikiem
        store = getattr(self.request.user, 'store', None)
        if not store:
            raise PermissionDenied("Nie masz przypisanego sklepu.")
        # Zwróć queryset tylko z projektami tego sklepu
        return Portfolio.objects.filter(store=store)