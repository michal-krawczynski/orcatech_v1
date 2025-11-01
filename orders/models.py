from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from carts.models import Address, Customer, Cart, CartItem
from configurator_product_orders.models import ConfiguratorOrder
from products.models import Product
from shipping.models import ShippingMethod, ParcelLocker
from stores.models import Store


# ── base mixins ───────────────────────────────────────────────────────────────

class CreatedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class TimestampedModel(CreatedModel):
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class PaymentMethod(models.Model):
    name = models.CharField(max_length=100)
    is_online = models.BooleanField(default=True)

    def __str__(self):
        return self.name


# ── orders ────────────────────────────────────────────────────────────────────

class OrderStatus(models.TextChoices):
    UNCONFIRMED = 'UNCONFIRMED', 'Niepotwierdzone'
    PENDING = 'PENDING', 'W trakcie'
    PAID = 'PAID', 'Opłacone'
    SHIPPED = 'SHIPPED', 'Wysłane'
    DELIVERED = 'DELIVERED', 'Dostarczone'
    CANCELLED = 'CANCELLED', 'Anulowane'


class Order(TimestampedModel):
    parent_order = models.ForeignKey(
        'self', on_delete=models.CASCADE, null=True, blank=True,
        related_name='child_orders'
    )
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL,
                                 null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.SET_NULL,
                             null=True, blank=True)
    status = models.CharField(max_length=15,
                              choices=OrderStatus.choices,
                              default=OrderStatus.UNCONFIRMED)
    store = models.ForeignKey(
        Store,
        on_delete=models.PROTECT,
        null=True, blank=True,
        related_name='orders'
    )

    # addresses
    shipping_address = models.ForeignKey(Address,
                                         related_name='shipping_orders',
                                         on_delete=models.PROTECT)
    invoice_different = models.BooleanField(default=False)
    invoice_address = models.ForeignKey(Address,
                                        related_name='invoice_orders',
                                        null=True, blank=True,
                                        on_delete=models.PROTECT)

    # shipping method & cost
    shipping_method = models.ForeignKey(ShippingMethod, on_delete=models.PROTECT)
    shipping_price_net = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    shipping_price_gross = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    shipping_vat_rate = models.DecimalField(max_digits=4, decimal_places=2, default=23)

    # tracking & parcel locker
    tracking_number = models.CharField(max_length=100, blank=True)
    tracking_url = models.URLField(blank=True)
    shipping_label_url = models.URLField(blank=True)
    parcel_locker = models.ForeignKey(ParcelLocker,
                                      on_delete=models.SET_NULL,
                                      null=True, blank=True)

    shipping_status = models.CharField(
        max_length=20,
        choices=[
            ('PENDING', 'Oczekuje na wysyłkę'),
            ('READY', 'Gotowe'),
            ('IN_TRANSIT', 'W transporcie'),
            ('DELIVERED', 'Dostarczono'),
            ('RETURNED', 'Zwrócono'),
            ('FAILED', 'Niedostarczone'),
        ],
        default='PENDING'
    )
    shipping_created_at = models.DateTimeField(null=True, blank=True)
    shipping_sent_at = models.DateTimeField(null=True, blank=True)
    shipping_delivered_at = models.DateTimeField(null=True, blank=True)
    estimated_delivery_date = models.DateField(null=True, blank=True)

    # courier / COD
    courier_notes = models.TextField(blank=True)
    requires_cod = models.BooleanField(default=False)
    cod_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # dimensions & weight
    package_width = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    package_height = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    package_depth = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    package_weight = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    total_price_net = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_price_gross = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    class Meta:
        ordering = ['-created_at']

    def set_paid(self):
        if self.status != OrderStatus.PAID:
            self.status = OrderStatus.PAID
            self.paid_at = timezone.now()
            self.save(update_fields=['status', 'paid_at'])

    def calculate_totals(self):
        """Sumuje ceny z OrderItem i zapisuje."""
        net = Decimal('0.00')
        for item in self.items.select_related('product'):
            net += item.price * item.quantity  # price = cena netto w modelu OrderItem
        self.total_price_net   = net
        self.total_price_gross = net * Decimal('1.23')  # lub stawka VAT z pola
        self.save(update_fields=['total_price_net', 'total_price_gross'])





class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    quantity = models.PositiveIntegerField(default=1)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    configurator_order = models.ForeignKey(
        ConfiguratorOrder,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="order_items"
    )

    def __str__(self):
        return f"Order #{self.order.id} – {self.product} x{self.quantity}"

    @property
    def total_price(self):
        return self.price * self.quantity

    @property
    def total_net_price(self):
        return (self.product.price_net if self.product else Decimal('0.00')) * self.quantity

class PaymentTransaction(models.Model):
    STATUS_PENDING  = 'PENDING'
    STATUS_PAID     = 'PAID'
    STATUS_FAILED   = 'FAILED'

    order           = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='transactions')
    store           = models.ForeignKey(Store , on_delete=models.CASCADE)
    payment_method  = models.ForeignKey(PaymentMethod, on_delete=models.PROTECT)
    amount          = models.DecimalField(max_digits=10, decimal_places=2)

    # -------- Tpay ----------
    recipient_id    = models.CharField(max_length=64)           # store.tpay_recipient_account
    transaction_id  = models.CharField(max_length=64)           # wspólne dla całego splita
    operation_nr    = models.CharField(max_length=64, blank=True)  # nr operacji po opłaceniu
    redirect_url    = models.URLField()                         # jeden i ten sam dla wszystkich
    status          = models.CharField(max_length=10,
                                       choices=[(s, s) for s in (STATUS_PENDING, STATUS_PAID, STATUS_FAILED)],
                                       default=STATUS_PENDING)
    created_at      = models.DateTimeField(auto_now_add=True)
    updated_at      = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('order', 'store')   # 1 wpis per child-order
