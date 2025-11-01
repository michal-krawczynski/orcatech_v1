from django.db import models


class ShippingMethod(models.Model):
    PROVIDER_CHOICES = [
        ('INPOST', 'InPost Paczkomaty'),
        ('INPOST_KURIER', 'InPost Kurier'),
        ('DPD', 'DPD'),
        ('DHL', 'DHL'),
        ('POCZTA', 'Poczta Polska'),
        ('POCZTEX', 'Pocztex'),
    ]

    name = models.CharField(max_length=100)
    provider = models.CharField(max_length=20, choices=PROVIDER_CHOICES)
    base_price = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)
    estimated_delivery_time = models.CharField(max_length=50)
    max_weight = models.DecimalField(max_digits=6, decimal_places=2)
    api_key = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"{self.get_provider_display()} – {self.name}"


class ShippingRate(models.Model):
    shipping_method = models.ForeignKey(ShippingMethod, on_delete=models.CASCADE)
    weight_from = models.DecimalField(max_digits=6, decimal_places=2)
    weight_to = models.DecimalField(max_digits=6, decimal_places=2)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.shipping_method} ({self.weight_from}–{self.weight_to}kg): {self.price}zł"


class ParcelLocker(models.Model):
    external_id = models.CharField(max_length=50)
    name = models.CharField(max_length=100)
    address = models.CharField(max_length=255)
    postal_code = models.CharField(max_length=6)
    city = models.CharField(max_length=100)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} – {self.address}"
