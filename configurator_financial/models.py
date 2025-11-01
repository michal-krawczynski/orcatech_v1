from decimal import Decimal

from django.db import models
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.validators import MinValueValidator, MaxValueValidator

class FinancialRecord(models.Model):
    component_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)  # Generic relation
    component_id = models.PositiveIntegerField()
    component = GenericForeignKey('component_type', 'component_id')
    name = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Optional name for the configurator_financial record."
    )
    cost = models.DecimalField(max_digits=10, decimal_places=2, help_text="Koszt komponentu.")
    margin = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=0.4,
        validators=[MinValueValidator(0), MaxValueValidator(1)],
        help_text="Marża (domyślnie 40%)."
    )
    vat_rate = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=0.23,
        validators=[MinValueValidator(0), MaxValueValidator(1)],
        help_text="Stawka VAT (domyślnie 23%)."
    )

    @property
    def net_price(self):
        """Cena netto"""
        return Decimal(self.cost) * (Decimal(1) + Decimal(self.margin))

    @property
    def gross_price(self):
        """Cena brutto"""
        return Decimal(self.net_price) * (Decimal(1) + Decimal(self.vat_rate))

    def __str__(self):
        return f"FinancialRecord - {self.component_type} (ID: {self.component_id}, Net Price: {self.net_price:.2f})"


class ProductFinancial(models.Model):
    product = models.OneToOneField(
        'configurator_products.ConfiguratorProduct',
        on_delete=models.CASCADE,
        related_name="financial_data",
        help_text="The product associated with these configurator_financial records."
    )
    financial_records = models.ManyToManyField(
        FinancialRecord,
        related_name="configurator_products",
        help_text="Financial records linked to this product."
    )

    def average_margin(self):
        """Calculate the average margin across all linked configurator_financial records."""
        return self.financial_records.aggregate(avg_margin=models.Avg('margin'))['avg_margin'] or 0

    def __str__(self):
        return f"Product Financial - {self.product.name}"