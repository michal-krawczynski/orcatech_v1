from decimal import Decimal
from django.conf import settings
from django.db import models
from configurator_product_orders.models import ConfiguratorOrder
from products.models import Product


# ── base mixins ───────────────────────────────────────────────────────────────

class CreatedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class TimestampedModel(CreatedModel):
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


# ── addresses & contacts ──────────────────────────────────────────────────────

class Address(models.Model):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    company = models.CharField(max_length=255, blank=True)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)

    address = models.CharField(max_length=255)
    postal_code = models.CharField(max_length=6)
    city = models.CharField(max_length=100)
    country = models.CharField(max_length=100, default='Polska')

    def __str__(self):
        return f"{self.first_name} {self.last_name}, {self.address}, {self.city}"


# ── customer & cart ──────────────────────────────────────────────────────────

class Customer(CreatedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True, blank=True
    )
    type_of_client = models.CharField(
        max_length=10,
        choices=(('private', 'Osoba prywatna'), ('company', 'Firma')),
        default='private'
    )
    company_name = models.CharField(max_length=255, blank=True)
    nip = models.CharField(max_length=20, blank=True)

    address = models.ForeignKey(Address, null=True, blank=True, on_delete=models.SET_NULL)

    def __str__(self):
        if self.user:
            return f"{self.user.email} (id={self.user.id})"
        return f"Guest {self.address.email}"


class Cart(CreatedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True, blank=True
    )
    session_key = models.CharField(max_length=255, null=True, blank=True, unique=True)

    total_net_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_gross_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_vat = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))

    def recalculate_totals(self):
        net = gross = Decimal("0.00")
        items = self.items.select_related("product")
        cfg_ids = [i.configurator_order_id for i in items if i.configurator_order_id]

        cfg_map = {
            c.id: c for c in ConfiguratorOrder.objects.filter(id__in=cfg_ids)
        }

        for i in items:
            if i.product:
                net += i.product.price_net * i.quantity
                gross += i.product.price_gross * i.quantity
            elif i.configurator_order_id:
                cfg = cfg_map.get(i.configurator_order_id)
                if cfg:
                    net += cfg.total_price_netto * i.quantity
                    gross += cfg.total_price_brutto * i.quantity

        self.total_net_price = net
        self.total_gross_price = gross
        self.total_vat = gross - net
        self.save(update_fields=["total_net_price", "total_gross_price", "total_vat"])

    def __str__(self):
        return self.user.email if self.user else f"Guest Cart {self.session_key}"


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    configurator_order_id = models.IntegerField(null=True, blank=True)
    configurator_data = models.JSONField(null=True, blank=True)

    def __str__(self):
        if self.product:
            return f"{self.product.name} x{self.quantity}"
        return f"Config #{self.configurator_order_id} x{self.quantity}"

    @property
    def _unit_net(self):
        if self.product:
            return self.product.price_net
        return Decimal(self.configurator_data.get('price_net', '0.00'))

    @property
    def _unit_gross(self):
        if self.product:
            return self.product.price_gross
        return Decimal(self.configurator_data.get('price_gross', '0.00'))

    @property
    def price_net(self):
        return self._unit_net * self.quantity

    @property
    def price_gross(self):
        return self._unit_gross * self.quantity

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self.cart.recalculate_totals()

    def delete(self, *args, **kwargs):
        super().delete(*args, **kwargs)
        self.cart.recalculate_totals()
