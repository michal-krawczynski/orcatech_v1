import logging
from rest_framework import serializers

from stores.serializers import StoreSerializer
from .models import Product, Category, ProductImage, ProductSpec, Stock, CategorySpecDefinition

logger = logging.getLogger(__name__)


class CategorySerializer(serializers.ModelSerializer):
    children = serializers.SerializerMethodField()
    fullPath = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = ['id', 'name', 'description', 'parent', 'group', 'children', 'fullPath']

    def get_children(self, obj):
        """Rekursywne pobieranie dzieci kategorii."""
        if obj.get_children().exists():
            return CategorySerializer(obj.get_children(), many=True).data
        return None

    def get_fullPath(self, obj):
        """Generowanie pełnej ścieżki kategorii (listy ID parentów oraz bieżącej kategorii)."""
        path = []
        current = obj
        while current is not None:
            path.insert(0, current.id)
            current = current.parent  # Przejście do kategorii nadrzędnej
        return path


class ProductImageSerializer(serializers.ModelSerializer):
    """Serializer dla obrazów produktów."""
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = ['id', 'image', 'alt_text', 'image_url']

    def get_image_url(self, obj):
        """Buduje pełny URL do obrazu."""
        request = self.context.get('request')
        if obj.image and request:
            return request.build_absolute_uri(obj.image.url)
        return None


class ProductSpecSerializer(serializers.ModelSerializer):
    """Serializer dla specyfikacji produktów."""

    class Meta:
        model = ProductSpec
        fields = ['id', 'key', 'value']


class ProductSerializer(serializers.ModelSerializer):
    categories = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
        many=True,
    )
    categories_read = CategorySerializer(many=True, read_only=True)

    gallery = ProductImageSerializer(many=True, read_only=True)
    gallery_data = serializers.ListField(
        child=serializers.ImageField(),
        write_only=True,
        required=False
    )

    specs = ProductSpecSerializer(many=True, read_only=True)
    specs_data = serializers.ListField(
        child=serializers.DictField(child=serializers.CharField(), required=True),
        write_only=True,
        required=False
    )
    store = StoreSerializer(read_only=True)

    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id', 'name', 'description', 'cost', 'margin_percent',
            'price_net', 'price_gross', 'vat_rate', 'is_promo',
            'created_at', 'image', 'image_url', 'categories', 'categories_read',
            'gallery', 'gallery_data', 'specs', 'specs_data', 'ean', 'store', 'store_id', 'sales_count',
            'rating',
            'rating_count',
        ]
        read_only_fields = ['price_net', 'price_gross', 'created_at', 'sales_count', 'rating', 'rating_count']

    def get_image_url(self, obj):
        request = self.context.get('request')
        if obj.image and request:
            return request.build_absolute_uri(obj.image.url)
        return None

    def create(self, validated_data):
        gallery_data = validated_data.pop('gallery_data', [])
        specs_data = validated_data.pop('specs_data', [])
        categories = validated_data.pop('categories', [])

        # Tworzenie produktu
        product = Product.objects.create(**validated_data)

        # Tworzenie relacji z kategoriami
        product.categories.set(categories)

        # Dodanie zdjęć galerii
        for image in gallery_data:
            ProductImage.objects.create(product=product, image=image)

        # Dodanie specyfikacji
        for spec in specs_data:
            ProductSpec.objects.create(product=product, **spec)

        # Obliczenie cen
        product.calculate_prices()

        return product

    def update(self, instance, validated_data):
        gallery_data = validated_data.pop('gallery_data', None)
        specs_data = validated_data.pop('specs_data', None)
        categories = validated_data.pop('categories', None)

        # Aktualizacja danych produktu
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        # Aktualizacja kategorii
        if categories is not None:
            instance.categories.set(categories)

        # Aktualizacja galerii
        if gallery_data is not None:
            instance.gallery.all().delete()
            for image in gallery_data:
                ProductImage.objects.create(product=instance, image=image)

        # Aktualizacja specyfikacji
        if specs_data is not None:
            instance.specs.all().delete()
            for spec in specs_data:
                ProductSpec.objects.create(product=instance, **spec)

        instance.calculate_prices()
        return instance


class StockSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_ean = serializers.CharField(source="product.ean", read_only=True)

    class Meta:
        model = Stock
        fields = ['id', 'product', 'product_name', 'product_ean', 'delivery_number', 'serial_number', 'quantity',
                  'created_at']


class CategorySpecDefinitionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategorySpecDefinition
        fields = ['id', 'spec_key']



