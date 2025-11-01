from rest_framework import serializers
from configurator_product_orders.models import ConfiguratorOrder, OrderStatus, SelectedOption


class OrderSerializer(serializers.ModelSerializer):
    barcode_image = serializers.SerializerMethodField()

    class Meta:
        model = ConfiguratorOrder
        fields = [
            'id',
            'product',
            'total_price_netto',
            'total_price_brutto',
            'created_at',
            'serial_number',
            'barcode_image'
        ]

    def get_barcode_image(self, obj):
        request = self.context.get('request')
        return request.build_absolute_uri(obj.barcode_image.url) if obj.barcode_image and request else None


class OrderDetailSerializer(serializers.ModelSerializer):
    customer = serializers.SerializerMethodField()
    details = serializers.SerializerMethodField()
    barcode_image = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    price_net = serializers.ReadOnlyField(source='total_price_netto')
    price_gross = serializers.ReadOnlyField(source='total_price_brutto')

    class Meta:
        model = ConfiguratorOrder
        fields = [
            'id',
            'customer',
            'type',
            'status',
            'barcode_image',
            'created_at',
            'total_price_netto',
            'price_net',
            'total_price_brutto',
            'price_gross',
            'serial_number',
            'details',
        ]

    def get_customer(self, obj):
        return {
            "name": obj.client_firstname,
            "surname": obj.client_surname,
            "address": obj.client_address,
            "city": obj.client_city,
            "postal_code": obj.client_postal_code,
            "country": obj.client_country,
            "phone": obj.client_phone,
        }

    def get_barcode_image(self, obj):
        request = self.context.get('request')
        return request.build_absolute_uri(obj.barcode_image.url) if obj.barcode_image and request else None

    def get_status(self, obj):
        return {
            "id": obj.status.id if obj.status else None,
            "name": obj.status.status if obj.status else "Brak statusu"
        }

    def get_details(self, obj):
        details = {}
        if obj.dimensions:
            details["dimensions"] = {
                "x": obj.dimensions.get("x"),
                "y": obj.dimensions.get("y"),
                "z": obj.dimensions.get("z"),
                "diameter": obj.dimensions.get("diameter"),
                "area": obj.dimensions.get("area"),
                "volume": obj.dimensions.get("volume"),
                "netPrice": obj.dimensions.get("netPrice"),
                "grossPrice": obj.dimensions.get("grossPrice"),
            }

        if hasattr(obj, "selected_options"):
            details["selected_options"] = [
                {
                    "step_name": so.option.step.name if hasattr(so.option, 'step') else "",
                    "option_id": so.option.id,
                    "name": so.option.name,
                    "description": so.option.description
                }
                for so in obj.selected_options.select_related("option__step").all()
            ]

        return details


class SelectedOptionSerializer(serializers.ModelSerializer):
    option_id = serializers.IntegerField(source='option.id')
    name = serializers.CharField(source='option.name')
    description = serializers.CharField(source='option.description', allow_null=True, required=False)
    cost = serializers.SerializerMethodField()
    margin = serializers.SerializerMethodField()

    class Meta:
        model = SelectedOption
        fields = ['option_id', 'name', 'description', 'cost', 'margin']

    def get_cost(self, obj):
        return str(obj.option.cost or 0)

    def get_margin(self, obj):
        return str(obj.option.margin or 0)


class ConfiguratorOrderDetailSerializer(serializers.ModelSerializer):
    barcode_image = serializers.SerializerMethodField()
    details = serializers.SerializerMethodField()
    price_netto = serializers.DecimalField(source='total_price_netto', max_digits=10, decimal_places=2)
    price_brutto = serializers.DecimalField(source='total_price_brutto', max_digits=10, decimal_places=2)
    product_name = serializers.CharField(source='product.name', read_only=True)
    product_image = serializers.SerializerMethodField()

    class Meta:
        model = ConfiguratorOrder
        fields = [
            'id',
            'product_name',
            'product_image',
            'barcode_image',
            'created_at',
            'price_netto',
            'price_brutto',
            'serial_number',
            'details'
        ]

    def get_barcode_image(self, obj):
        return obj.barcode_image.url if obj.barcode_image else None

    def get_product_image(self, obj):
        if obj.product and obj.product.img and hasattr(obj.product.img, 'url'):
            return obj.product.img.url
        return None

    def get_details(self, obj):
        return {
            "dimensions": obj.dimensions or {},
            "selected_options": SelectedOptionSerializer(obj.selected_options.all(), many=True).data
        }


class ConfiguratorOrderSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name")
    product_image = serializers.SerializerMethodField()
    price_netto = serializers.DecimalField(
        max_digits=12, decimal_places=2, source="total_price_netto")
    price_brutto = serializers.DecimalField(
        max_digits=12, decimal_places=2, source="total_price_brutto")
    details = serializers.SerializerMethodField()

    class Meta:
        model = ConfiguratorOrder
        fields = [
            "id",
            "product_name",
            "product_image",
            "barcode_image",  # to już jest ImageField.url
            "created_at",
            "price_netto",
            "price_brutto",
            "serial_number",
            "details",
        ]

    # ---------- helpers ----------
    def get_product_image(self, obj):
        return obj.product.img.url if obj.product and obj.product.img else None

    def get_details(self, obj):
        """
        Skleja strukturę:
        {
          "dimensions": {...},
          "selected_options": [
              { "step_name": "...", "name": "..." },
              ...
          ]
        }
        """
        dims = obj.dimensions or {}

        opts = [
            {
                "step_name": so.option.step.name,
                "name": so.option.name,
            }
            for so in obj.selected_options
            .select_related("option", "option__step")
        ]

        return {"dimensions": dims, "selected_options": opts}
