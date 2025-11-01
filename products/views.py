import json
import logging
from urllib.parse import unquote

import requests
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum, Count
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import viewsets, status, filters, parsers
from rest_framework.decorators import action
from rest_framework.generics import RetrieveAPIView, get_object_or_404, ListAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from orders.services import TpayClient
from stores.models import Store
from stores.serializers import StoreSerializer, StoreCreateSerializer, StoreBySlugSerializer, AllStoreSerializer
from .models import Product, Category, ProductImage, Stock, ProductSpec, AttributeValue, Attribute
from .serializers import ProductSerializer, CategorySerializer, CategorySpecDefinitionSerializer, \
    ProductImageSerializer, StockSerializer

logger = logging.getLogger(__name__)


class ProductViewSet(viewsets.ModelViewSet):
    """
    Widok do obsługi CRUD dla produktów.

    Umożliwia filtrowanie m.in.:
    - Po kategorii (parametr ?category_id=<id>)
    - Po promocji (parametr ?promo=true)
    - Po wielu specyfikacjach (parametry ?spec_<key>=<value>)
      np. ?spec_chipset=Z370&spec_socket=1151
    - Wyszukiwanie tekstowe w nazwie i opisie (?search=...)
    - Filtrowanie po EAN (?ean=...)
    """
    serializer_class = ProductSerializer
    queryset = Product.objects.all()
    permission_classes = [AllowAny]

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        store_slug = self.kwargs.get('store_slug') or params.get('store_slug')
        if store_slug:
            qs = qs.filter(store__slug=store_slug)
        # 1. Kategorie (z MPTT) i potomkowie
        category_id = params.get('category_id')
        if category_id:
            try:
                cat = Category.objects.get(pk=category_id)
                descendants = cat.get_descendants(include_self=True)
                qs = qs.filter(categories__in=descendants)
            except Category.DoesNotExist:
                return Product.objects.none()

        # 2. Promocje
        if params.get('promo') == 'true':
            qs = qs.filter(is_promo=True)

        # 3. Atrybuty dynamicznie (format attrs=attrId:Value,comma separated)
        attrs = params.getlist('attrs')  # ?attrs=3:Red&attrs=4:XL
        for raw in attrs:
            try:
                aid, val = raw.split(':', 1)
                qs = qs.filter(attributes__attribute_id=aid, attributes__value=val)
            except ValueError:
                continue

        # 4. Zakres cen
        price_min = params.get('price_min')
        price_max = params.get('price_max')
        if price_min:
            qs = qs.filter(price__gte=price_min)
        if price_max:
            qs = qs.filter(price__lte=price_max)

        # 5. Tekstowe wyszukiwanie
        search = params.get('search')
        if search:
            qs = qs.filter(
                Q(name__icontains=search) |
                Q(description__icontains=search) |
                Q(store__name__icontains=search)
            )

        return qs.distinct()

    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(qs)
        serializer = self.get_serializer(page or qs, many=True)

        # Building facet data
        facet_data = {}
        # Kategorie facet (counts)
        cat_counts = qs.values('categories__name').annotate(count=Count('id'))
        facet_data['categories'] = [{'name': c['categories__name'], 'count': c['count']} for c in cat_counts]

        # Atrybuty
        for attr in Attribute.objects.all():
            vals = AttributeValue.objects.filter(attribute=attr, product__in=qs)
            vals = vals.values('value').annotate(count=Count('product')).order_by('-count')
            if vals:
                facet_data[attr.name] = list(vals)

        # Price ranges example
        # Price ranges example (net price)

        from django.db.models import Min, Max

        price_range = qs.aggregate(
            min_price=Min('price_net'),
            max_price=Max('price_net'),
        )
        facet_data['price'] = {
            'min': price_range['min_price'],
            'max': price_range['max_price'],
        }

        return Response({
            'count': self.paginator.page.paginator.count,
            'next': self.paginator.get_next_link(),
            'previous': self.paginator.get_previous_link(),
            'results': serializer.data,
            'facets': facet_data
        })

    @action(detail=False, methods=['get'], url_path='suggest')
    def suggest(self, request):
        """
        Zwraca 1-5 najpopularniejszych produktów pasujących do parametru ?q=...
        """
        q = request.query_params.get('q', '')
        if not q:
            return Response([])

        qs = self.get_queryset()  # lub Product.objects.all()
        qs = qs.filter(name__icontains=q).order_by('-sales_count')[:5]

        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)


class ProductRatingAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        """
        POST /api/products/<pk>/rate/
        body: { "rating": 4.5 }
        """
        rating_value = request.data.get('rating')
        if not rating_value:
            return Response({"error": "Rating value is required"}, status=400)

        try:
            rating_float = float(rating_value)
        except ValueError:
            return Response({"error": "Invalid rating value"}, status=400)

        if rating_float < 1 or rating_float > 5:
            return Response({"error": "Rating must be between 1 and 5"}, status=400)

        try:
            product = Product.objects.get(pk=pk)
        except Product.DoesNotExist:
            return Response({"error": "Product not found"}, status=404)

        # (opcjonalna) weryfikacja, czy user faktycznie kupił ten produkt
        # ...

        product.update_rating(rating_float)
        return Response({
            "message": "Rating updated",
            "rating": str(product.rating),
            "rating_count": product.rating_count
        })


class CategoryViewSet(viewsets.ModelViewSet):
    """
    Widok CRUD dla kategorii z obsługą MPTT.
    """
    queryset = Category.objects.filter(parent=None)
    serializer_class = CategorySerializer
    permission_classes = [AllowAny]

    @action(detail=True, methods=['get'])
    def filters(self, request, pk=None):
        """
        Dodatkowa akcja, która zwraca możliwe klucze i wartości specyfikacji
        występujące w produktach należących do danej kategorii (łącznie z podkategoriami).

        Endpoint: /categories/<pk>/filters/
        """
        category = self.get_object()

        # Pobierz produkty w tej kategorii (i jej podkategoriach):
        # Jeżeli chcesz wyłącznie z tej kategorii bez podkategorii, usuń .get_descendants(...)
        desc_categories = category.get_descendants(include_self=True)
        products = Product.objects.filter(categories__in=desc_categories).distinct()

        # Wyciągamy specyfikacje tych produktów
        specs_qs = ProductSpec.objects.filter(product__in=products)

        # Zbiór unikalnych kluczy specyfikacji
        distinct_keys = specs_qs.values_list('key', flat=True).distinct()

        # Dla każdego klucza pobieramy listę unikalnych wartości
        filters_data = {}
        for key in distinct_keys:
            distinct_values = specs_qs.filter(key=key).values_list('value', flat=True).distinct()
            filters_data[key] = list(distinct_values)

        return Response(filters_data)

    @action(detail=True, methods=['get'])
    def spec_keys(self, request, pk=None):
        """
        Zwraca typowe klucze specyfikacji zdefiniowane dla danej kategorii.
        GET /categories/<pk>/spec_keys/
        """
        category = self.get_object()
        # Pobieramy definicje specyfikacji
        definitions = category.spec_definitions.all()
        serializer = CategorySpecDefinitionSerializer(definitions, many=True)
        return Response(serializer.data)


class ProductImageViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Prosty widok do odczytu zdjęć produktów.
    """
    queryset = ProductImage.objects.all()
    serializer_class = ProductImageSerializer


class StockUpdateAPIView(APIView):
    """
    API do aktualizacji stanów magazynowych.
    Obsługuje wiele numerów seryjnych w jednej dostawie.
    """

    def post(self, request):
        data = request.data
        ean = data.get('ean')
        delivery_number = data.get('delivery_number')
        serial_numbers = data.get('serial_numbers', [])  # Lista numerów seryjnych

        if not ean or not delivery_number or not serial_numbers:
            return Response(
                {"error": "Numer EAN, numer dostawy i lista numerów seryjnych są wymagane."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Wyszukaj produkt po EAN
        try:
            product = Product.objects.get(ean=ean)
        except Product.DoesNotExist:
            return Response({"error": "Nie znaleziono produktu o podanym numerze EAN."},
                            status=status.HTTP_404_NOT_FOUND)

        # Utwórz (lub pobierz, jeśli istnieje) rekord dla każdego numeru seryjnego
        created_records = []
        for serial_number in serial_numbers:
            stock, created = Stock.objects.get_or_create(
                product=product,
                delivery_number=delivery_number,
                serial_number=serial_number,
                defaults={'quantity': 1},  # Każdy numer seryjny to jedna sztuka
            )
            created_records.append({
                'serial_number': serial_number,
                'created': created,  # True, jeśli rekord został stworzony
            })

        return Response({
            "message": f"Zaktualizowano stany magazynowe dla {len(created_records)} numerów seryjnych.",
            "details": created_records
        }, status=status.HTTP_200_OK)


class StockSearchAPIView(APIView):
    """
    API do wyszukiwania stanów magazynowych po numerze EAN.
    Zwraca informacje o produkcie i liście wpisów magazynowych.
    """

    def get(self, request):
        ean = request.query_params.get('ean')

        if not ean:
            return Response({"error": "Numer EAN jest wymagany."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            product = Product.objects.get(ean=ean)
        except Product.DoesNotExist:
            return Response({"error": "Nie znaleziono produktu o podanym numerze EAN."},
                            status=status.HTTP_404_NOT_FOUND)

        # Pobierz wpisy magazynowe dla produktu
        stock_entries = Stock.objects.filter(product=product)

        # Serializuj dane produktu
        product_serializer = ProductSerializer(product, context={'request': request})

        # Serializuj dane stanów magazynowych
        stock_serializer = StockSerializer(stock_entries, many=True)

        return Response({
            "product": product_serializer.data,
            "stocks": stock_serializer.data
        }, status=status.HTTP_200_OK)


class ProductStockSummaryAPIView(APIView):
    """
    API do pobierania sumarycznej ilości produktu w magazynie.
    Zwraca zliczoną kolumnę 'quantity' ze wszystkich wpisów magazynowych.
    """

    def get(self, request, product_id):
        try:
            product = Product.objects.get(id=product_id)
        except Product.DoesNotExist:
            return Response({"error": "Nie znaleziono produktu."}, status=status.HTTP_404_NOT_FOUND)

        # Zsumuj quantity ze wszystkich wpisów stock
        total_quantity = Stock.objects.filter(product=product).aggregate(
            total_quantity=Sum('quantity')
        )['total_quantity'] or 0  # Jeśli brak danych, to 0

        return Response({
            "product": {
                "id": product.id,
                "name": product.name,
                "ean": product.ean,
            },
            "total_quantity": total_quantity,
        }, status=status.HTTP_200_OK)


class StoreDetailAPIView(RetrieveAPIView):
    queryset = Store.objects.all()
    serializer_class = StoreSerializer
    permission_classes = [AllowAny]  # lub dostosuj według potrzeb


class StoreProductViewSet(viewsets.ModelViewSet):
    """
    Endpointy CRUD dla produktów sklepowych.
    Produkty są filtrowane po sklepie sprzedawcy (request.user.store).
    Przy tworzeniu produktu automatycznie przypisywany jest sklep zalogowanego sprzedawcy.
    """
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        # Jeśli użytkownik nie ma przypisanego sklepu, zwracamy pusty queryset
        if not hasattr(user, 'store'):
            return Product.objects.none()
        return Product.objects.filter(store=user.store)

    def perform_create(self, serializer):
        user = self.request.user
        if not hasattr(user, 'store'):
            raise ValidationError("Użytkownik nie ma przypisanego sklepu.")
        serializer.save(store=user.store)


class StoreCategoryListAPIView(APIView):
    """
    Endpoint zwracający listę kategorii, które są używane przez produkty
    w sklepie sprzedawcy.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        if not hasattr(user, 'store'):
            return Response([])
        # Filtrujemy kategorie przypisane do produktów należących do sklepu sprzedawcy
        categories = Category.objects.filter(products__store=user.store).distinct()
        serializer = CategorySerializer(categories, many=True)
        return Response(serializer.data)


class StoreListForOwnerAPIView(APIView):
    permission_classes = [IsAuthenticated]  # tylko zalogowani

    def get(self, request):
        # Pobieramy sklepy, gdzie owner == aktualny user
        user = request.user
        if request.user.is_superuser:
            stores = Store.objects.all()
        else:
            stores = Store.objects.filter(owner=user)

        # Serializujemy
        serializer = StoreSerializer(stores, many=True)
        return Response(serializer.data, status=200)


class StoreCreateAPIView(APIView):
    """
    POST /api/stores/
    Content‑Type: multipart/form-data
    ───────────────
    ▸ pliki:  logo, banner
    ▸ pola tekstowe + JSON‑stringi (website, address, person, bankAccount, phone)
    """
    permission_classes = [IsAuthenticated]
    parser_classes = [parsers.MultiPartParser, parsers.FormParser, parsers.JSONParser]

    JSON_FIELDS = {"website", "address", "person", "bankAccount", "phone"}

    # ------------------------------------------------------------------ POST
    @transaction.atomic
    def post(self, request):
        data = request.data.copy()

        # ── zamień string → list/dict dla pól JSON przesłanych w multipart
        for key in self.JSON_FIELDS:
            if key in data and isinstance(data[key], str):
                try:
                    data[key] = json.loads(data[key])
                except json.JSONDecodeError:
                    return Response(
                        {key: "Nieprawidłowy JSON"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        # ── walidacja i utworzenie modelu
        serializer = StoreCreateSerializer(data=data, context={"request": request})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        store: Store = serializer.save()

        # ── rejestracja pełnego konta w Tpay (/accounts)
        client = TpayClient()
        try:
            resp = client.create_account(
                client.build_account_payload(store)
            )

            # ───────── wyciągamy ID konta ─────────
            if "id" in resp:  # aktualny format
                account_id = resp["id"]
            elif "accountId" in resp:  # starszy wariant
                account_id = resp["accountId"]
            elif "data" in resp and "id" in resp["data"]:  # historyczny
                account_id = resp["data"]["id"]
            else:
                logger.error("Nieznany format odpowiedzi Tpay: %s", resp)
                raise ValueError("Brak ID konta w odpowiedzi Tpay")

            store.tpay_account_id = str(account_id)
            store.save(update_fields=["tpay_account_id"])

        except Exception as exc:
            logger.exception("Tpay /accounts error: %s", exc)
            transaction.set_rollback(True)
            return Response(
                {"tpay": f"Błąd rejestracji w Tpay: {exc}"},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        # ── odpowiedź
        return Response(
            {
                "message": "Sklep utworzony pomyślnie.",
                "store": {
                    "id": store.id,
                    "name": store.name,
                    "slug": store.slug,
                    "tpay_account_id": store.tpay_account_id,
                    "created_at": store.created_at,
                },
            },
            status=status.HTTP_201_CREATED,
        )


class StoreDetailBySlugAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, slug):
        decoded_slug = unquote(slug)
        store = get_object_or_404(Store, slug=decoded_slug)
        serializer = StoreBySlugSerializer(store)
        return Response(serializer.data)


class StoreListAPIView(ListAPIView):
    permission_classes = [AllowAny]
    queryset = Store.objects.all()
    serializer_class = AllStoreSerializer
    filter_backends = [filters.SearchFilter, DjangoFilterBackend]
    search_fields = ['name', 'location']


class EditStoreAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, slug):
        store = get_object_or_404(Store, slug=slug, owner=request.user)
        serializer = StoreSerializer(store, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=400)


class TpayCategoryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            client = TpayClient()
            url = client._url("/accounts/category")
            headers = client._headers()

            response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()

            return Response(response.json(), status=status.HTTP_200_OK)

        except requests.RequestException as exc:
            logger.exception("Błąd pobierania kategorii Tpay: %s", exc)
            return Response(
                {"detail": "Błąd podczas pobierania kategorii Tpay"},
                status=status.HTTP_502_BAD_GATEWAY
            )


class TpayCategoryDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, category_id: int):
        """
        GET /api/tpay/categories/{category_id}/
        Pobiera z Tpay szczegóły pojedynczej kategorii (w tym np. mcc).
        """
        client = TpayClient()
        try:
            url = client._url(f"/accounts/category/{category_id}")
            headers = client._headers()
            resp = requests.get(url, headers=headers, timeout=10)
            resp.raise_for_status()
            return Response(resp.json(), status=status.HTTP_200_OK)

        except requests.RequestException as exc:
            logger.exception("Błąd pobierania szczegółów kategorii Tpay: %s", exc)
            return Response(
                {"detail": "Błąd podczas pobierania szczegółów kategorii Tpay"},
                status=status.HTTP_502_BAD_GATEWAY
            )



class TpayLegalFormView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """
        GET /api/tpay/legal-forms/
        Pobiera z Tpay listę form prawnych.
        """
        client = TpayClient()
        try:
            url = client._url("accounts/legalForm")
            headers = client._headers()
            resp = requests.get(url, headers=headers, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            # oczekujemy { "result": "success", "list": [ {id, name}, ... ] }
            return Response(data.get("list", []), status=status.HTTP_200_OK)
        except requests.RequestException as exc:
            logger.exception("Błąd pobierania form prawnych Tpay: %s", exc)
            return Response(
                {"detail": "Błąd podczas pobierania form prawnych Tpay"},
                status=status.HTTP_502_BAD_GATEWAY
            )
