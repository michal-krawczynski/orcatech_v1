from decimal import Decimal

from rest_framework import serializers
from django.conf import settings

from orders.models import (
    Cart, CartItem, Customer, Order, OrderItem,
    ShippingMethod, ParcelLocker, Address, PaymentMethod
)
from products.models import Product
from stores.models import Store
from configurator_product_orders.models import ConfiguratorOrder
from configurator_product_orders.serializers import ConfiguratorOrderDetailSerializer
from products.serializers import ProductSerializer


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = (
            "id",
            "first_name", "last_name",
            "company",
            "email", "phone",
            # --- właściwe pola adresowe ---
            "address",  # ul. + nr
            "postal_code",
            "city",
            "country",
        )
        read_only_fields = ("id",)


class CustomerSerializer(serializers.ModelSerializer):
    # przyjmujemy pełny JSON lub samo ID
    address = AddressSerializer()
    address_id = serializers.PrimaryKeyRelatedField(
        queryset=Address.objects.all(),
        source='address',
        write_only=True,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Customer
        fields = (
            'id', 'user', 'type_of_client',
            'company_name', 'nip',
            'address', 'address_id',
        )
        read_only_fields = ('id', 'user')

    # -------------- create ---------------
    def create(self, validated_data):
        user = validated_data.get("user")

        # 1️⃣  Jeśli jest user → get_or_create
        if user is not None:
            customer, created = Customer.objects.get_or_create(
                user=user,
                defaults=validated_data,   # gdy tworzymy po raz pierwszy
            )
            if not created:
                # opcjonalnie aktualizuj inne pola (adres, nip …)
                for field, value in validated_data.items():
                    if field != "user":
                        setattr(customer, field, value)
                customer.save()
            return customer

        # 2️⃣  Gość (user=None) – tworzymy normalnie

        address_data = validated_data.pop('address', None)

        if isinstance(address_data, Address):
            address = address_data
        elif isinstance(address_data, dict):
            address = Address.objects.create(**address_data)
        elif address_data is None:
            address = None  # gość bez danych adresowych
        else:
            # address_id już zamienione na instancję
            address = address_data

        # Customer.user ustawiamy najwyżej wyżej (OrderSerializer)
        return Customer.objects.create(address=address, **validated_data)

    def update(self, instance, validated_data):
        addr_data = validated_data.pop('address', None)
        if addr_data:
            AddressSerializer().update(instance.address, addr_data)
        return super().update(instance, validated_data)


class CartItemSerializer(serializers.ModelSerializer):
    product = ProductSerializer(read_only=True)
    product_id = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(), source='product', write_only=True, required=False
    )
    total_net = serializers.SerializerMethodField()
    total_gross = serializers.SerializerMethodField()
    configurator_order = serializers.SerializerMethodField()

    class Meta:
        model = CartItem
        fields = (
            'id', 'product', 'product_id', 'quantity',
            'total_net', 'total_gross', 'configurator_order'
        )
        read_only_fields = ('id',)

    def get_configurator_order(self, obj):
        if not obj.configurator_order_id:
            return None
        try:
            cfg = ConfiguratorOrder.objects.get(id=obj.configurator_order_id)
            return ConfiguratorOrderDetailSerializer(cfg, context=self.context).data
        except ConfiguratorOrder.DoesNotExist:
            return {'error': 'Not found'}

    def get_total_net(self, obj):
        if obj.product:
            return obj.product.price_net * obj.quantity
        return Decimal(obj.configurator_data.get('price_net', '0.00')) * obj.quantity

    def get_total_gross(self, obj):
        if obj.product:
            return obj.product.price_gross * obj.quantity
        return Decimal(obj.configurator_data.get('price_gross', '0.00')) * obj.quantity


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    total_net = serializers.DecimalField(
        max_digits=10, decimal_places=2, source='total_net_price', read_only=True
    )
    total_gross = serializers.DecimalField(
        max_digits=10, decimal_places=2, source='total_gross_price', read_only=True
    )
    total_vat = serializers.DecimalField(
        max_digits=10, decimal_places=2, read_only=True
    )

    class Meta:
        model = Cart
        fields = ('id', 'session_key', 'items', 'total_net', 'total_gross', 'total_vat')
        read_only_fields = ('id', 'session_key')


class OrderItemSerializer(serializers.ModelSerializer):
    product = ProductSerializer(read_only=True)
    product_id = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(),
        source="product",
        write_only=True
    )
    total_net = serializers.SerializerMethodField()
    total_gross = serializers.SerializerMethodField()
    configurator_order = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = (
            'id', 'product', 'product_id', 'quantity', 'price',
            'total_net', 'total_gross', 'configurator_order'
        )
        read_only_fields = ('id',)

    def validate(self, attrs):
        if attrs.get("product") is None:
            raise serializers.ValidationError({
                "product_id": "Pole wymagane"
            })
        return attrs

    def get_configurator_order(self, obj):
        if not obj.configurator_order_id:
            return None
        try:
            cfg = ConfiguratorOrder.objects.get(id=obj.configurator_order_id)
            return ConfiguratorOrderDetailSerializer(cfg, context=self.context).data
        except ConfiguratorOrder.DoesNotExist:
            return {'error': 'Not found'}

    def get_total_net(self, obj):
        return (obj.product.price_net if obj.product else Decimal('0.00')) * obj.quantity

    def get_total_gross(self, obj):
        return (obj.product.price_gross if obj.product else Decimal('0.00')) * obj.quantity


class PaymentMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentMethod
        fields = ('id', 'name', 'is_online')


class OrderSerializer(serializers.ModelSerializer):
    # FK przekazywane jako liczby
    store_id = serializers.PrimaryKeyRelatedField(
        queryset=Store.objects.all(),
        source='store',
        write_only=True,
        required=False,
        allow_null=True,
    )
    shipping_method_id = serializers.PrimaryKeyRelatedField(
        queryset=ShippingMethod.objects.all(),
        source='shipping_method',
        write_only=True,
    )
    shipping_address_id = serializers.PrimaryKeyRelatedField(
        queryset=Address.objects.all(),
        source='shipping_address',
        write_only=True,
        required=False,
        allow_null=True,
    )
    invoice_address_id = serializers.PrimaryKeyRelatedField(
        queryset=Address.objects.all(),
        source='invoice_address',
        write_only=True,
        required=False,
        allow_null=True,
    )

    # zagnieżdżone obiekty
    customer = CustomerSerializer()
    shipping_address = AddressSerializer()
    invoice_address = AddressSerializer(required=False, allow_null=True)
    items = OrderItemSerializer(many=True)

    # pola obliczane
    total_price_net = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    total_price_gross = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Order
        fields = (
            'id',
            'store_id',
            'customer',
            'shipping_address', 'invoice_address',
            'shipping_address_id', 'invoice_address_id',
            'shipping_method_id',
            'requires_cod', 'courier_notes',
            'items',
            'total_price_net', 'total_price_gross',
        )
        read_only_fields = ('id', 'total_price_net', 'total_price_gross')

    # -------------- create ---------------
    def create(self, validated_data):
        request = self.context.get('request')
        user = getattr(request, 'user', None)

        # 1. wyjmij zagnieżdżone struktury
        cust_data = validated_data.pop('customer')
        ship_data = validated_data.pop('shipping_address')
        inv_data = validated_data.pop('invoice_address', None)
        items = validated_data.pop('items')
        store = validated_data.pop('store', None)

        # 2. adresy
        def _ensure_address(data):
            if data is None:
                return None
            if isinstance(data, Address):
                return data
            return Address.objects.create(**data)

        ship_addr = _ensure_address(ship_data)
        inv_addr = _ensure_address(inv_data)

        # 3. klient (może być guest)
        customer = CustomerSerializer().create({
            **cust_data,
            'address': ship_addr,
            'user': user  # przekaż, jeśli trzeba
        })

        # 4. pozostale proste pola
        shipping_method = validated_data.pop('shipping_method')
        requires_cod = validated_data.pop('requires_cod', False)
        courier_notes = validated_data.pop('courier_notes', '')

        # 5. order
        order = Order.objects.create(
            user=user,
            customer=customer,
            shipping_address=ship_addr,
            invoice_address=inv_addr,
            store=store,
            shipping_method=shipping_method,
            requires_cod=requires_cod,
            courier_notes=courier_notes,
        )

        # 6. pozycje i suma
        total_net = Decimal('0.00')
        for row in items:
            product = row.get("product")
            qty = int(row.get('quantity', 1))
            price_net = product.price_net if product else Decimal(row.get('price', '0.00'))
            total_net += price_net * qty

            OrderItem.objects.create(
                order=order,
                product=product,
                quantity=qty,
                price=price_net,
                configurator_order_id=row.get('configurator_order_id')
            )

        order.total_price_net = total_net
        order.total_price_gross = (total_net * Decimal('1.23')).quantize(Decimal('0.01'))
        order.save(update_fields=['total_price_net', 'total_price_gross'])

        return order


class ShippingMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShippingMethod
        fields = ('id', 'name', 'provider', 'base_price', 'estimated_delivery_time')


class ParcelLockerSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParcelLocker
        fields = (
            'id', 'external_id', 'name', 'address', 'postal_code', 'city',
            'latitude', 'longitude'
        )

# fugronetka
