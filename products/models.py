from decimal import Decimal
from django.db import models
from django.conf import settings
from mptt.fields import TreeForeignKey
from mptt.models import MPTTModel

from stores.models import Store


class Attribute(models.Model):
    name = models.CharField(max_length=100)


class AttributeValue(models.Model):
    attribute = models.ForeignKey(Attribute, on_delete=models.CASCADE, related_name='values')
    value = models.CharField(max_length=100)


class Category(MPTTModel):
    """
    Model kategorii z obsługą hierarchii i grupowania.
    """
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    parent = TreeForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='children',
        verbose_name="Kategoria nadrzędna"
    )
    group = models.CharField(
        max_length=100,
        blank=True,
        help_text="Opcjonalna nazwa grupy kategorii"
    )

    class MPTTMeta:
        order_insertion_by = ['name']

    def __str__(self):
        return f"{self.name} ({self.parent.name if self.parent else 'Root'})"


class Product(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)

    # Koszt, marża, cena
    cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    margin_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    price_net = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    price_gross = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    ean = models.CharField(max_length=13, unique=True, blank=True, null=True)
    # Oczywiście można trzymać VAT w ustawieniach lub w polu product
    vat_rate = models.DecimalField(max_digits=4, decimal_places=2, default=23.00)

    created_at = models.DateTimeField(auto_now_add=True)

    categories = models.ManyToManyField(Category, related_name="products")
    attributes = models.ManyToManyField(AttributeValue, blank=True)
    image = models.ImageField(upload_to='products/', null=True, blank=True)
    configurator_code = models.CharField(max_length=50, blank=True, null=True, unique=True)
    configurator_order_id = models.IntegerField(blank=True, null=True)
    store = models.ForeignKey(Store,
        on_delete=models.SET_NULL,
        related_name='products',
        null=True,
        blank=True,
        help_text="Sklep, do którego produkt należy. Jeśli puste, produkt jest przypisany do głównego sklepu."
    )

    # Kategoria specjalna: "Promocja"?
    # Możemy zamiast tego zrobić pole is_promo = models.BooleanField(default=False)
    is_promo = models.BooleanField(default=False)

    sales_count = models.PositiveIntegerField(default=0, help_text="Całkowita liczba sprzedanych sztuk")
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=0, help_text="Średnia ocena 1-5")
    rating_count = models.PositiveIntegerField(default=0, help_text="Ile osób wystawiło ocenę")

    def __str__(self):
        return self.name

    def calculate_prices(self):
        """
        Na podstawie cost, margin_percent, vat_rate
        liczymy price_net i price_gross.
        """
        # price_net = cost + (cost * (margin_percent / 100))
        net = self.cost + (self.cost * (self.margin_percent / 100))
        self.price_net = net
        # brutto = net + vat
        # vat_rate 23% => brutto = net * (1 + (vat_rate / 100))
        vat_multiplier = 1 + (self.vat_rate / 100)
        self.price_gross = Decimal(net) * Decimal(vat_multiplier)
        # Po przeliczeniu musimy zapisać
        self.save()

    @property
    def image_url(self):
        """
        Zwraca pełny URL do obrazu.
        """
        if self.image:
            return f"{settings.MEDIA_URL}{self.image}"
        return None

    # Metoda pomocnicza do aktualizacji ratingu
    def update_rating(self, new_rating):
        """
        new_rating - ocena wystawiona przez jednego użytkownika (np. w skali 1-5)
        """
        total = self.rating * self.rating_count
        total += new_rating
        self.rating_count += 1
        self.rating = total / self.rating_count
        self.save()


class ProductImage(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE,
        related_name='gallery'
    )
    image = models.ImageField(upload_to='products/gallery/')
    alt_text = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"Gallery image for {self.product.name}"


class ProductSpec(models.Model):
    """
    Klucz-wartość do specyfikacji np.
    'Pamięć (MB)' -> '8192'
    'Częstotliwość (MHz)' -> '3200'
    """
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE,
        related_name='specs'
    )
    key = models.CharField(max_length=100)
    value = models.CharField(max_length=200)

    def __str__(self):
        return f"{self.key}: {self.value} for {self.product.name}"


class Stock(models.Model):
    """
    Model magazynu dla produktów.
    """
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE,
        related_name='stock'
    )
    delivery_number = models.CharField(max_length=100, help_text="Numer dostawy")
    serial_number = models.CharField(max_length=100, unique=True, help_text="Numer seryjny produktu")
    quantity = models.PositiveIntegerField(default=0, help_text="Liczba produktów w magazynie")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Stock for {self.product.name} (Delivery: {self.delivery_number}, Serial: {self.serial_number})"


class CategorySpecDefinition(models.Model):
    """
    Model przechowujący typowe (domyślne) klucze specyfikacji
    przypisane do danej kategorii.
    """
    category = models.ForeignKey(
        'Category',
        on_delete=models.CASCADE,
        related_name='spec_definitions'
    )
    spec_key = models.CharField(max_length=100, help_text="Nazwa klucza specyfikacji")

    class Meta:
        # Możesz dodać np. unikalność w obrębie jednej kategorii
        unique_together = ('category', 'spec_key')
        verbose_name = "Definicja specyfikacji kategorii"
        verbose_name_plural = "Definicje specyfikacji kategorii"

    def __str__(self):
        return f"{self.category.name} - {self.spec_key}"
