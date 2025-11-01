import logging
from collections import defaultdict
from decimal import Decimal

import requests
from django.db import transaction
from django.utils import timezone
from rest_framework import viewsets, mixins, status
from rest_framework.decorators import action
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from backend import settings
from orders.models import (
    Cart, CartItem, Order, Customer, OrderItem,
    ShippingMethod, ParcelLocker, OrderStatus, PaymentTransaction, PaymentMethod)
from shipping.models import ShippingRate
from orders.serializers import (
    CartSerializer, CartItemSerializer, OrderSerializer,
    CustomerSerializer, ShippingMethodSerializer,
    ParcelLockerSerializer, PaymentMethodSerializer
)
from configurator_product_orders.models import ConfiguratorOrder
from orders.services import TpayClient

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
        """GET /cart/ — zwraca koszyk"""
        cart = self._get_or_create_cart()
        serializer = CartSerializer(cart, context={'request': request})
        return Response(serializer.data)

    @action(detail=False, methods=['delete'], permission_classes=[AllowAny])
    def clear(self, request):
        """DELETE /cart/clear/ — czyści koszyk"""
        cart = self._get_or_create_cart()
        cart.items.all().delete()
        return Response({'message': 'Cart cleared.'}, status=status.HTTP_204_NO_CONTENT)


class CartItemViewSet(CartMixin,
                      mixins.CreateModelMixin,
                      mixins.UpdateModelMixin,
                      mixins.DestroyModelMixin,
                      mixins.ListModelMixin,
                      viewsets.GenericViewSet):
    """
    CRUD dla pozycji koszyka + PATCH update‑quantity
    -----------------------------------------------
    PATCH /api/orders/cart-items/update-quantity/
        {
          "cart_item_id":  42,
          "quantity":      3
        }
    """
    serializer_class = CartItemSerializer
    permission_classes = [AllowAny]

    # ------- standardowe metody -------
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

    # ------- NOWY endpoint PATCH -------
    @action(detail=False, methods=["patch"], url_path="update-quantity")
    def update_quantity(self, request):
        """
        Oczekuje 2 pól:
            • cart_item_id – ID pozycji w koszyku
            • quantity     – nowa ilość (>0)
        Zwraca zaktualizowany CartItem.
        """
        cart = self._get_or_create_cart()
        cart_item_id = request.data.get("cart_item_id")
        quantity = request.data.get("quantity")

        # --- walidacja wejścia ---
        if cart_item_id is None or quantity is None:
            return Response(
                {"detail": "cart_item_id i quantity są wymagane"},
                status=status.HTTP_400_BAD_REQUEST
            )
        try:
            quantity = int(quantity)
            assert quantity > 0
        except (ValueError, AssertionError):
            return Response(
                {"detail": "quantity musi być dodatnią liczbą całkowitą"},
                status=status.HTTP_400_BAD_REQUEST
            )

        # --- znajdź pozycję w bieżącym koszyku ---
        try:
            item = cart.items.get(pk=cart_item_id)
        except CartItem.DoesNotExist:
            return Response(
                {"detail": "Nie znaleziono pozycji w koszyku"},
                status=status.HTTP_404_NOT_FOUND
            )

        # --- aktualizacja + odpowiedź ---
        item.quantity = quantity
        item.save(update_fields=["quantity"])

        serializer = self.get_serializer(item)
        return Response(serializer.data, status=status.HTTP_200_OK)


class AddConfiguratorOrderToCartView(CartMixin, APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        order_id = request.data.get('configurator_order_id')
        qty = int(request.data.get('quantity', 1))
        if not order_id:
            return Response({'error': 'configurator_order_id is required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            cfg = ConfiguratorOrder.objects.get(id=order_id)
        except ConfiguratorOrder.DoesNotExist:
            return Response({'error': 'ConfiguratorOrder not found.'}, status=status.HTTP_404_NOT_FOUND)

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
            cart=cart, configurator_order_id=cfg.id,
            defaults=data
        )
        if not created:
            item.quantity += qty
            item.save()
        serializer = CartItemSerializer(item, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class CustomerViewSet(mixins.CreateModelMixin,
                      mixins.RetrieveModelMixin,
                      mixins.UpdateModelMixin,
                      viewsets.GenericViewSet):
    """Operacje na profilu klienta"""
    serializer_class = CustomerSerializer

    def get_permissions(self):
        if self.action == 'create':
            return [AllowAny()]
        return [IsAuthenticated()]

    def get_object(self):
        return Customer.objects.get(user=self.request.user)


class OrderViewSet(viewsets.ModelViewSet):
    """Operacje na zamówieniach i finalize checkout"""
    queryset = Order.objects.all()
    serializer_class = OrderSerializer

    def get_permissions(self):
        if self.action == 'list' and 'datetime' in self.request.query_params:
            return [IsAuthenticated()]
        if self.action == 'create':
            return [IsAuthenticated()]
        if self.action == 'finalize':
            return [IsAuthenticated()]
        return [IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if user.is_authenticated:
            return Order.objects.all() if user.is_superuser else Order.objects.filter(user=user)
        return Order.objects.none()

    def perform_create(self, serializer):
        order = serializer.save()
        order.calculate_totals()

    def list(self, request, *args, **kwargs):
        """
        GET /api/orders/?limit=1&datetime=YYYY-MM-DDTHH:MM:SS
        – zwraca anonimowo nowe zamówienia dla Furgonetki
        """
        qs = self.get_queryset().order_by('created_at')
        # filtr po dacie
        dt = request.query_params.get('datetime')
        if dt:
            qs = qs.filter(created_at__gte=dt)
        # limit wyników
        limit = request.query_params.get('limit')
        if limit:
            qs = qs[:int(limit)]
        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'], url_path='my-orders')
    def my_orders(self, request, pk=None):
        order = self.get_object()  # sprawdza pk
        if order.user != request.user:
            return Response(status=403)
        ser = self.get_serializer(order)
        return Response(ser.data)

    # ----------------------------------------------------- finalize checkout --
    @action(detail=False, methods=["post"], url_path="finalize")
    @transaction.atomic
    def finalize(self, request):
        """
        • Gdy `order_id` → finalizuje istniejący order (master lub child).
        • Gdy brak `order_id` → buduje master + childy z koszyka i finalizuje.
          – 1 płatność  ➜  N sub-merchantów w childTransactions.
        • Zwraca `redirect_url` do Tpay oraz dane zamówień.
        """
        user = request.user
        data = request.data

        # -----------------------------------------------------------------
        # ①  Pobierz lub zbuduj master + children
        # -----------------------------------------------------------------
        if order_id := data.get("order_id"):
            master = get_object_or_404(Order, id=order_id, user=user)

            # childy gotowe?
            children_qs = master.child_orders.all()
            if children_qs.exists():
                children = list(children_qs)

            # single-store master
            elif master.store_id:
                children = [master]

            # brak store_id → rozbijamy pozycje
            else:
                if not master.items.exists():
                    return Response(
                        {"error": "Master order jest pusty."}, status=400
                    )

                groups = defaultdict(list)
                for itm in master.items.all():
                    store = (
                        itm.product.store
                        if itm.product
                        else getattr(itm, "configurator_order", None).store
                    )
                    if not store:
                        return Response(
                            {"error": f"Pozycja {itm.id} bez sklepu."}, status=400
                        )
                    groups[store].append(itm)

                if len(groups) == 1:
                    store = next(iter(groups))
                    master.store = store
                    master.save(update_fields=["store"])
                    children = [master]
                else:
                    children = []
                    for store, items in groups.items():
                        child = Order.objects.create(
                            parent_order=master,
                            user=user,
                            customer=master.customer,
                            shipping_address=master.shipping_address,
                            invoice_address=master.invoice_address,
                            store=store,
                            shipping_method=master.shipping_method,
                            requires_cod=master.requires_cod,
                            courier_notes=master.courier_notes,
                            status=OrderStatus.PENDING,
                        )
                        net = Decimal("0.00")
                        for itm in items:
                            itm.order = child
                            itm.save(update_fields=["order"])
                            net += itm.price * itm.quantity
                        child.total_price_net = net
                        child.total_price_gross = (net * Decimal("1.23")).quantize(
                            Decimal("0.01")
                        )
                        child.save(
                            update_fields=["total_price_net", "total_price_gross"]
                        )
                        children.append(child)

            master.status = OrderStatus.PENDING
            master.save(update_fields=["status"])

        else:
            # --- checkout z koszyka --------------------------------------
            try:
                cart = Cart.objects.get(user=user)
            except Cart.DoesNotExist:
                return Response({"error": "Cart is empty"}, status=400)

            # master
            master_ser = OrderSerializer(
                data={**data, "user": user.id, "parent_order": None},
                context={"request": request},
            )
            master_ser.is_valid(raise_exception=True)
            master = master_ser.save()

            # childy z koszyka
            groups = defaultdict(list)
            for ci in cart.items.all():
                store = (
                    ci.product.store
                    if ci.product
                    else getattr(ci, "configurator_order", None).store
                )
                if not store:
                    return Response(
                        {"error": f"Cart item {ci.id} bez sklepu."}, status=400
                    )
                groups[store].append(ci)

            children = []
            for store, items in groups.items():
                child_ser = OrderSerializer(
                    data={
                        **data,
                        "user": user.id,
                        "store_id": store.id,
                        "parent_order": master.id,
                    },
                    context={"request": request},
                )
                child_ser.is_valid(raise_exception=True)
                child = child_ser.save()

                net = Decimal("0.00")
                for ci in items:
                    OrderItem.objects.create(
                        order=child,
                        product=ci.product,
                        quantity=ci.quantity,
                        price=ci.product.price_net if ci.product else ci.price,
                        configurator_order_id=getattr(ci, "configurator_order_id", None),
                    )
                    net += (
                               ci.product.price_net if ci.product else ci.price
                           ) * ci.quantity

                child.total_price_net = net
                child.total_price_gross = (net * Decimal("1.23")).quantize(
                    Decimal("0.01")
                )
                child.status = OrderStatus.PENDING
                child.save()
                children.append(child)

            cart.items.all().delete()

        # -----------------------------------------------------------------
        # ②  Buduj payload childTransactions do Tpay v1
        # -----------------------------------------------------------------
        pos_id = settings.TPAY_MAIN_POS_ID
        tpay = TpayClient()
        child_tx, pt_objects = [], []

        for child in children:
            store = child.store
            merchant_id = store.ensure_tpay_account()  # id sub-konta
            amount_gr = int(child.total_price_gross * 100)  # grosze

            # opis + lista produktów (max 50 według Tpay)
            products = []
            for itm in child.items.all()[:50]:
                name = itm.product.name if itm.product else "Custom item"
                products.append(
                    {
                        "name": name[:255],
                        "externalId": str(itm.product_id or itm.id),
                        "quantity": float(itm.quantity),
                        "unitPrice": int(itm.price * 100),
                    }
                )

            child_tx.append(
                {
                    "amount": amount_gr,
                    "description": f"Order {child.id}",
                    "merchant": {"id": merchant_id},
                    "products": products,
                }
            )

            pt_objects.append(
                {
                    "order": child,
                    "store": store,
                    "amount": child.total_price_gross,
                    "recipient_id": merchant_id,
                }
            )

        if not child_tx:
            return Response({"error": "No payable items"}, status=400)

        # -----------------------------------------------------------------
        # ③  Rejestracja w Tpay Marketplace
        # -----------------------------------------------------------------
        try:
            tpay_resp = tpay.register_marketplace_transaction(
                title=f"Zamówienie {master.id}",
                hidden_description=f"Master {master.id}",
                billing_email=master.shipping_address.email,
                pos_id=pos_id,
                child_tx=child_tx,
            )
        except Exception as exc:
            logger.error("Tpay error: %s", exc, exc_info=True)
            return Response({"error": "Tpay registration failed"}, status=502)

        trx_id = tpay_resp["transaction_id"]
        pay_url = tpay_resp["payment_url"]

        # -----------------------------------------------------------------
        # ④  Zapis PaymentTransaction
        # -----------------------------------------------------------------
        pay_method, _ = PaymentMethod.objects.get_or_create(name="Tpay")
        PaymentTransaction.objects.bulk_create(
            [
                PaymentTransaction(
                    order=d["order"],
                    store=d["store"],
                    payment_method=pay_method,
                    amount=d["amount"],
                    recipient_id=d["recipient_id"],
                    transaction_id=trx_id,
                    redirect_url=pay_url,
                )
                for d in pt_objects
            ]
        )

        # -----------------------------------------------------------------
        # ⑤  Response
        # -----------------------------------------------------------------
        return Response(
            {
                "redirect_url": pay_url,
                "master_order": OrderSerializer(
                    master, context={"request": request}
                ).data,
                "child_orders": OrderSerializer(
                    children, many=True, context={"request": request}
                ).data,
            },
            status=status.HTTP_201_CREATED,
        )


class StoreOrderViewSet(viewsets.ReadOnlyModelViewSet):
    """Zamówienia widoczne dla właściciela sklepu."""
    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        store = getattr(self.request.user, 'store', None)
        return Order.objects.filter(store=store) if store else Order.objects.none()

    @action(detail=True, methods=['patch'])
    def update_status(self, request, pk=None):
        order = self.get_object()
        if order.store.owner != request.user:
            return Response({'error': 'Forbidden'}, status=403)
        new_status = request.data.get('status')
        if new_status not in dict(OrderStatus.choices):
            return Response({'error': 'Invalid status'}, status=400)
        order.status = new_status
        order.save()
        return Response(self.get_serializer(order).data)


class ShippingMethodViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ShippingMethod.objects.filter(is_active=True)
    serializer_class = ShippingMethodSerializer
    permission_classes = [AllowAny]

    @action(detail=True, methods=['post'])
    def calculate_rate(self, request, pk=None):
        method = self.get_object()
        weight = float(request.data.get('weight', 0))
        try:
            rate = ShippingRate.objects.get(shipping_method=method, weight_from__lte=weight, weight_to__gte=weight)
            return Response({'price': float(rate.price), 'eta': method.estimated_delivery_time})
        except ShippingRate.DoesNotExist:
            return Response({'error': 'Rate not found'}, status=400)


class ParcelLockerViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ParcelLocker.objects.filter(is_active=True)
    serializer_class = ParcelLockerSerializer

    @action(detail=False, methods=['get'])
    def near(self, request):
        lat = request.query_params.get('lat')
        lng = request.query_params.get('lng')
        if not lat or not lng:
            return Response({'error': 'lat and lng required'}, status=400)
        resp = requests.get('https://api-shipx-pl.easypack24.net/v1/points',
                            params={'relative_point': f'{lat},{lng}', 'limit': 10})
        return Response(resp.json())


class OrderPaymentInitView(APIView):
    """
    • Dla master‑zamówienia tworzy transakcję marketplace.
    • Zwraca jednego `payment_url` (do przekierowania frontu).
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        master = get_object_or_404(Order, pk=pk, user=request.user)

        if master.status != OrderStatus.UNCONFIRMED:
            return Response({'detail': 'Order already processed.'}, status=400)

        # --- sub‑orders, kwoty, sub‑konta ---------------------------------
        children = list(master.child_orders.all()) or [master]

        client = TpayClient()
        for o in children:
            # tworzy subkonto, jeśli brak
            o.store.ensure_tpay_account()

        tx_id, pay_url = client.register_marketplace_transaction(
            master_order=master,
            child_orders=children,
        )

        # --- zapis transakcji --------------------------------------------
        pm = get_object_or_404(
            PaymentMethod, name__iexact='tpay', is_online=True
        )
        PaymentTransaction.objects.create(
            order=master,
            payment_method=pm,
            amount=master.total_price_gross,
            tpay_transaction_id=tx_id,
            redirect_url=pay_url,
            status=PaymentTransaction.Status.PENDING,
        )

        return Response({'payment_url': pay_url}, status=200)


class PaymentMethodViewSet(viewsets.ReadOnlyModelViewSet):
    """List available payment methods (e.g. Tpay, bank transfer, etc.)"""
    queryset = PaymentMethod.objects.filter(is_online=True)
    serializer_class = PaymentMethodSerializer
    permission_classes = [AllowAny]


class TpayCallbackView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data
        client = TpayClient()
        if not client.verify_callback(data):
            return Response('ERR', status=status.HTTP_400_BAD_REQUEST)

        # find the transaction
        tx = get_object_or_404(PaymentTransaction,
                               tpay_operation=data['operation_nr'])
        tx.status = 'PAID'
        tx.save(update_fields=['status'])

        # also mark the related order as paid
        order = tx.order
        order.status = OrderStatus.PAID
        order.save(update_fields=['status'])

        return Response('OK')
