import logging

import requests
from django.core.paginator import Paginator
from django.db import transaction
from oauth2_provider.contrib.rest_framework import OAuth2Authentication
from rest_framework.authentication import SessionAuthentication
from rest_framework.generics import ListAPIView, RetrieveAPIView

from rest_framework.permissions import IsAdminUser, AllowAny

from backend import settings
from configurator_product_orders.models import ConfiguratorOrder, OrderStatus
from configurator_product_orders.serializers import OrderSerializer, ConfiguratorOrderDetailSerializer, \
    ConfiguratorOrderSerializer
from configurator_products.serializers import ConfiguratorProductDetailSerializer

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from decimal import Decimal, InvalidOperation
from django.shortcuts import get_object_or_404

from configurator_products.models import ConfiguratorProduct, ConfigurationOption
from orders.models import Cart, CartItem
from orders.serializers import CartItemSerializer

logger = logging.getLogger(__name__)


class CreateOrderWithOptionsAPIView(APIView):
    """
    Endpoint tworzący zamówienie na podstawie wybranych opcji i wymiarów.
    Dane wejściowe (POST JSON) powinny zawierać:
      {
         "productId": <int>,
         "selectedOptions": [{"optionId": <int>}, ...],
         "dimensions": {"x": "<value>", "y": "<value>", "z": "<value>"},
         "recaptcha": "<token>"
      }
    Logika:
      - Weryfikacja reCAPTCHA.
      - Dla każdej opcji:
          * Jeśli opcja ma flagę show_z i x, y, z > 0:
              area_cm2 = 2 * (x*y + x*z + y*z)
          * W przeciwnym razie, jeśli opcja ma flagi show_x i show_y i x, y > 0:
              area_cm2 = x * y
          * Przeliczamy area_cm2 na m² (przez mnożenie przez 0.0001).
          * Pobieramy cenę jednostkową (netto/brutto) z FinancialRecord.
          * VAT_rate = (unit_gross_price / unit_net_price) - 1.
          * Cena opcji = unit_net_price * area (oraz analogicznie brutto).
      - Cena zamówienia = cena bazowa produktu + suma cen opcji.
      - Zamówienie trafia do koszyka.
    """
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):

        # Pobieramy dane z żądania
        product_id = request.data.get('productId')
        selected_options = request.data.get('selectedOptions', [])
        dimensions_data = request.data.get('dimensions', {})

        if not product_id or not selected_options or not dimensions_data:
            return Response(
                {"error": "Product ID, selected options and dimensions are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Pobieramy produkt
        product = get_object_or_404(ConfiguratorProduct, id=product_id)
        if not product.configurator_code:
            return Response({"error": "Product does not have a configurator code set."},
                            status=status.HTTP_400_BAD_REQUEST)

        # Walidacja opcji – wyciągamy optionId z danych
        option_ids = [opt.get("optionId") for opt in selected_options if opt.get("optionId")]
        options = ConfigurationOption.objects.filter(
            id__in=option_ids,
            step__product=product
        ).select_related('financial_record')
        if options.count() != len(option_ids):
            return Response({"error": "Invalid or mismatched options provided."}, status=status.HTTP_400_BAD_REQUEST)

        # Konwersja wymiarów (przyjmujemy, że są w centymetrach)
        try:
            x = Decimal(str(dimensions_data.get('x', 0)))
            y = Decimal(str(dimensions_data.get('y', 0)))
            z = Decimal(str(dimensions_data.get('z', 0)))
        except (InvalidOperation, TypeError):
            return Response({"error": "Invalid dimensions format."},
                            status=status.HTTP_400_BAD_REQUEST)

        # Konwersja z cm² na m²: 1 cm² = 0.0001 m²
        cm2_to_m2 = Decimal('0.0001')

        total_options_net = Decimal('0')
        total_options_gross = Decimal('0')
        computed_options = []

        # Dla każdej wybranej opcji obliczamy cenę na podstawie wyliczonej powierzchni
        for opt in selected_options:
            option_id = opt.get('optionId')
            if not option_id:
                continue

            option = get_object_or_404(ConfigurationOption, id=option_id)

            # Obliczamy powierzchnię – najpierw sprawdzamy, czy opcja ma flagę show_z i wszystkie wymiary > 0
            area_cm2 = None
            if option.show_z and x > 0 and y > 0 and z > 0:
                area_cm2 = 2 * (x * y + x * z + y * z)
            elif option.show_x and option.show_y and x > 0 and y > 0:
                area_cm2 = x * y

            # Jeśli nie uda się obliczyć powierzchni, traktujemy cenę tej opcji jako stałą (bez mnożnika)
            if area_cm2 is None:
                area = Decimal('1')
            else:
                area = area_cm2 * cm2_to_m2

            # Pobieramy dane finansowe opcji
            fin = option.financial_record
            if not fin or Decimal(str(fin.net_price)) == 0:
                continue

            try:
                unit_net_price = Decimal(str(fin.net_price))
                unit_gross_price = Decimal(str(fin.gross_price))
            except (InvalidOperation, TypeError):
                continue

            vat_rate = (unit_gross_price / unit_net_price) - Decimal('1')
            option_net_total = unit_net_price * area
            option_gross_total = option_net_total * (Decimal('1') + vat_rate)

            computed_options.append({
                "optionId": option_id,
                "area": float(area),
                "optionNetTotal": float(option_net_total),
                "optionGrossTotal": float(option_gross_total),
            })

            total_options_net += option_net_total
            total_options_gross += option_gross_total

        if total_options_net == 0:
            return Response(
                {"error": "Failed to calculate price based on selected options and dimensions."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Cena zamówienia = cena bazowa + suma cen opcji
        try:
            base_price = Decimal(product.base_price)
        except (InvalidOperation, TypeError):
            return Response({"error": "Invalid product base price."}, status=status.HTTP_400_BAD_REQUEST)

        total_price_netto = base_price + total_options_net
        total_price_brutto = total_price_netto * Decimal("1.23")  # przyjmujemy VAT 23%

        # Utwórz zamówienie
        order = ConfiguratorOrder.objects.create(
            product=product,
            total_price_netto=total_price_netto,
            total_price_brutto=total_price_brutto,
            dimensions=dimensions_data,
            user=request.user if request.user.is_authenticated else None
        )

        # Zapisz wybrane opcje
        for selected_option in selected_options:
            option_id = selected_option.get("optionId")
            option = options.get(id=option_id)
            order.selected_options.create(option=option)

        # Dodaj zamówienie do koszyka (dla zalogowanego użytkownika lub na podstawie sesji)
        if request.user.is_authenticated:
            cart, _ = Cart.objects.get_or_create(user=request.user)
        else:
            session_key = request.session.session_key
            if not session_key:
                request.session.create()
                session_key = request.session.session_key
            cart, _ = Cart.objects.get_or_create(session_key=session_key, user=None)

        cart_item, created = CartItem.objects.get_or_create(
            cart=cart,
            configurator_order_id=order.id,
            defaults={
                "quantity": 1,
                "configurator_data": {
                    "name": f"Configurator Order {product.name}",
                    "price_net": str(total_price_netto),
                    "price_gross": str(total_price_brutto),
                }
            }
        )
        if not created:
            cart_item.quantity += 1
            cart_item.save()

        serializer = CartItemSerializer(cart_item)
        result = {
            "message": "Order created successfully.",
            "order_id": order.id,
            "cartItem": serializer.data,
            "computedOptions": computed_options,
            "totalNetPrice": float(total_price_netto),
            "totalGrossPrice": float(total_price_brutto)
        }
        return Response(result, status=status.HTTP_201_CREATED)


class CombinedOrderListView(APIView):
    """
    API View to list orders from the Order model, sorted by created_at.
    """
    permission_classes = [IsAdminUser]
    authentication_classes = [OAuth2Authentication]

    def get(self, request):
        # Fetch all orders
        product_orders = ConfiguratorOrder.objects.all().order_by('-created_at')

        # Pagination
        page = request.query_params.get("page", 1)
        page_size = request.query_params.get("page_size", 10)
        paginator = Paginator(product_orders, page_size)

        try:
            paginated_orders = paginator.page(page)
        except Exception:
            return Response({"error": "Invalid page."}, status=status.HTTP_400_BAD_REQUEST)

        # Serialize data
        result = [OrderSerializer(order).data for order in paginated_orders]

        # Response
        return Response({
            "orders": result,
            "total": paginator.count,
            "page": page,
            "pages": paginator.num_pages,
        })






class UpdateOrderStatusAPIView(APIView):
    """
    API endpoint to update the status of an order.
    """
    authentication_classes = [OAuth2Authentication]
    permission_classes = [IsAdminUser]

    def patch(self, request, order_id):
        # Pobierz zamówienie na podstawie ID
        order = get_object_or_404(ConfiguratorOrder, id=order_id)

        # Pobierz ID statusu z żądania
        new_status_id = request.data.get('status')
        if not new_status_id:
            return Response({"error": "Missing 'status' field in request."}, status=status.HTTP_400_BAD_REQUEST)

        # Pobierz nowy status na podstawie ID
        new_status = get_object_or_404(OrderStatus, id=new_status_id)

        # Zaktualizuj status zamówienia
        order.status = new_status
        order.save()

        return Response({
            "message": f"Order status updated successfully to '{new_status.status}'.",
            "order_id": order.id,
            "new_status": new_status.status
        }, status=status.HTTP_200_OK)


class ProductDetailView(APIView):
    """
    API endpoint to retrieve product details.
    """
    permission_classes = [IsAdminUser]

    def get(self, request, product_id):
        # Pobierz produkt na podstawie ID
        product = get_object_or_404(ConfiguratorProduct, id=product_id)

        # Serializuj dane produktu
        serializer = ConfiguratorProductDetailSerializer(product)

        return Response(serializer.data, status=status.HTTP_200_OK)


class CartOrderDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, order_id):
        order = get_object_or_404(ConfiguratorOrder, id=order_id)

        if not order.user or order.user != request.user:
            return Response({"error": "Brak dostępu"}, status=status.HTTP_403_FORBIDDEN)

        return Response({
            "order_id": order.id,
            "product_id": order.product.id,
            "product_name": order.product.name,
            "selected_options": [
                {"name": opt.option.name} for opt in order.selected_options.all()
            ]
        }, status=200)


class StoreOwnerOrderListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        orders = ConfiguratorOrder.objects.filter(product__store__owner=request.user)
        data = []
        for order in orders:
            data.append({
                "id": order.id,
                "product": {
                    "id": order.product.id,
                    "name": order.product.name,
                },
                "created_at": order.created_at,
                "serial_number": order.serial_number,
                "barcode_image": order.barcode_image.url if order.barcode_image else None,
                "price_netto": float(order.total_price_netto),
                "price_brutto": float(order.total_price_brutto),
                "dimensions": order.dimensions,
                "selected_options": [
                    {
                        "id": opt.option.id,
                        "name": opt.option.name,
                        "description": opt.option.description,
                        "cost": float(opt.option.cost),
                        "margin": float(opt.option.margin),
                    }
                    for opt in order.selected_options.all()
                ]
            })
        return Response(data, status=200)


class StoreOwnerOrderDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, order_id):
        order = get_object_or_404(ConfiguratorOrder, id=order_id)
        if order.product.store.owner != request.user:
            return Response({"error": "Brak dostępu"}, status=status.HTTP_403_FORBIDDEN)

        return Response({
            "id": order.id,
            "product": {
                "id": order.product.id,
                "name": order.product.name,
            },
            "created_at": order.created_at,
            "serial_number": order.serial_number,
            "barcode_image": order.barcode_image.url if order.barcode_image else None,
            "price_netto": float(order.total_price_netto),
            "price_brutto": float(order.total_price_brutto),
            "dimensions": order.dimensions,
            "selected_options": [
                {
                    "id": opt.option.id,
                    "name": opt.option.name,
                    "description": opt.option.description,
                    "cost": float(opt.option.cost),
                    "margin": float(opt.option.margin),
                }
                for opt in order.selected_options.all()
            ]
        }, status=200)


class CartConfiguratorOrderDetailView(RetrieveAPIView):
    """
    GET /api/configurator/configurator-orders/<id>/cart-details/
    Zwraca szczegóły konfiguratora w dokładnie takim samym formacie,
    jak widzisz w koszyku na froncie.
    """
    permission_classes = [IsAuthenticated]
    lookup_url_kwarg  = "order_id"
    queryset          = ConfiguratorOrder.objects.select_related("product")
    serializer_class  = ConfiguratorOrderSerializer

    def get_queryset(self):
        # ograniczamy do zamówień użytkownika
        return super().get_queryset().filter(user=self.request.user)



class ConfiguratorOrderDetailView(APIView):
    permission_classes = [IsAuthenticated]


    def get(self, request, order_id):
        order = get_object_or_404(ConfiguratorOrder, id=order_id)
        serializer = ConfiguratorOrderDetailSerializer(order, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)
