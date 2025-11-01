import logging
from rest_framework import viewsets, mixins, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404

from .models import Cart, CartItem, Customer
from .serializers import (
    CartSerializer, CartItemSerializer, CustomerSerializer
)
from configurator_product_orders.models import ConfiguratorOrder

logger = logging.getLogger(__name__)


class CartMixin:
    def _get_or_create_cart(self):
        user = getattr(self.request, 'user', None)
        if user and user.is_authenticated:
            cart, _ = Cart.objects.get_or_create(user=user)
        else:
            session_key = self.request.COOKIES.get('sessionid')
            if not session_key:
                self.request.session.create()
                session_key = self.request.session.session_key
            cart, _ = Cart.objects.get_or_create(session_key=session_key)
        return cart


class CartViewSet(CartMixin, viewsets.ViewSet):
    permission_classes = [AllowAny]

    def list(self, request):
        cart = self._get_or_create_cart()
        serializer = CartSerializer(cart, context={'request': request})
        return Response(serializer.data)

    @action(detail=False, methods=['delete'], permission_classes=[AllowAny])
    def clear(self, request):
        cart = self._get_or_create_cart()
        cart.items.all().delete()
        return Response({'message': 'Cart cleared.'}, status=status.HTTP_204_NO_CONTENT)


class CartItemViewSet(CartMixin,
                      mixins.CreateModelMixin,
                      mixins.UpdateModelMixin,
                      mixins.DestroyModelMixin,
                      mixins.ListModelMixin,
                      viewsets.GenericViewSet):
    serializer_class = CartItemSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        cart = self._get_or_create_cart()
        return CartItem.objects.filter(cart=cart)

    def perform_create(self, serializer):
        cart = self._get_or_create_cart()
        serializer.save(cart=cart)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["request"] = self.request
        return ctx

    @action(detail=False, methods=["patch"], url_path="update-quantity")
    def update_quantity(self, request):
        cart = self._get_or_create_cart()
        cart_item_id = request.data.get("cart_item_id")
        quantity = request.data.get("quantity")

        if cart_item_id is None or quantity is None:
            return Response({"detail": "cart_item_id i quantity są wymagane"}, status=400)
        try:
            quantity = int(quantity)
            assert quantity > 0
        except (ValueError, AssertionError):
            return Response({"detail": "quantity musi być dodatnią liczbą całkowitą"}, status=400)

        try:
            item = cart.items.get(pk=cart_item_id)
        except CartItem.DoesNotExist:
            return Response({"detail": "Nie znaleziono pozycji w koszyku"}, status=404)

        item.quantity = quantity
        item.save(update_fields=["quantity"])
        serializer = self.get_serializer(item)
        return Response(serializer.data, status=200)


class AddConfiguratorOrderToCartView(CartMixin, APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        order_id = request.data.get('configurator_order_id')
        qty = int(request.data.get('quantity', 1))
        if not order_id:
            return Response({'error': 'configurator_order_id is required.'}, status=400)
        try:
            cfg = ConfiguratorOrder.objects.get(id=order_id)
        except ConfiguratorOrder.DoesNotExist:
            return Response({'error': 'ConfiguratorOrder not found.'}, status=404)

        cart = self._get_or_create_cart()
        data = {
            'configurator_order_id': cfg.id,
            'configurator_data': {
                'price_net': str(cfg.total_price_netto),
                'price_gross': str(cfg.total_price_brutto),
                'serial_number': cfg.serial_number,
                'barcode_image': cfg.barcode_image.url if cfg.barcode_image else None,
            },
            'quantity': qty,
        }
        item, created = CartItem.objects.get_or_create(
            cart=cart, configurator_order_id=cfg.id, defaults=data
        )
        if not created:
            item.quantity += qty
            item.save()
        serializer = CartItemSerializer(item, context={'request': request})
        return Response(serializer.data, status=201)


class CustomerViewSet(mixins.CreateModelMixin,
                      mixins.RetrieveModelMixin,
                      mixins.UpdateModelMixin,
                      viewsets.GenericViewSet):
    serializer_class = CustomerSerializer

    def get_permissions(self):
        if self.action == 'create':
            return [AllowAny()]
        return [IsAuthenticated()]

    def get_object(self):
        return get_object_or_404(Customer, user=self.request.user)
