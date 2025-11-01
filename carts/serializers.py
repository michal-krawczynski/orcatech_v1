from decimal import Decimal
from rest_framework import serializers
from .models import Cart, CartItem, Customer, Address
from products.models import Product
from products.serializers import ProductSerializer
from configurator_product_orders.models import ConfiguratorOrder
from configurator_product_orders.serializers import ConfiguratorOrderDetailSerializer


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = (
            "id",
            "first_name", "last_name",
            "company",
            "email", "phone",
            "address",
            "postal_code",
            "city",
            "country",
        )
        read_only_fields = ("id",)


class CustomerSerializer(serializers.ModelSerializer):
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

    def create(self, validated_data):
        user = validated_data.get("user")
        if user is not None:
            customer, created = Customer.objects.get_or_create(
                user=user,
                defaults=validated_data,
            )
            if not created:
                for field, value in validated_data.items():
                    if field != "user":
                        setattr(customer, field, value)
                customer.save()
            return customer

        address_data = validated_data.pop('address', None)
        if isinstance(address_data, Address):
            address = address_data
        elif isinstance(address_data, dict):
            address = Address.objects.create(**address_data)
        elif address_data is None:
            address = None
        else:
            address = address_data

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
