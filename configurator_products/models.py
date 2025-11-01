import uuid
from decimal import Decimal

from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import JSONField
from django.db.models.signals import post_save
from django.dispatch import receiver

from configurator_financial.models import FinancialRecord, ProductFinancial
from stores.models import Store


class ConfiguratorProduct(models.Model):
    store = models.ForeignKey(
        Store,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='configurator_products',
        help_text="Który sklep jest właścicielem tego konfiguratora produktu."
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    base_price = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    img = models.ImageField(upload_to="product_images/", blank=True)
    configurator_code = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        unique=True,
        help_text="Unikalny kod przypisany produktowi z konfiguratora"
    )

    class Meta:
        verbose_name = "Produkt"
        verbose_name_plural = "Produkty"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.configurator_code:
            # Generujemy unikalny kod, np. pierwsze 8 znaków UUID
            self.configurator_code = str(uuid.uuid4())[:8]
        super().save(*args, **kwargs)


class ConfigurationStep(models.Model):
    product = models.ForeignKey(ConfiguratorProduct, on_delete=models.CASCADE, related_name="configuration_steps")
    name = models.CharField(max_length=255)  # Nazwa etapu (np. Wybór stylu rozkładania)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField()  # Kolejność w konfiguracji
    dimension_flags = JSONField(
        blank=True,
        null=True,
        help_text="Określa, które wymiary (x, y, z) powinny być widoczne na tym etapie konfiguracji."
    )
    previous_step = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="next_steps",
        help_text="The previous step in the configuration process."
    )
    next_step = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="previous_steps"
    )

    class Meta:
        verbose_name = "Etap konfiguracji"
        verbose_name_plural = "Etapy konfiguracji"
        ordering = ['order']

    def get_dimension_flags(self):
        return self.dimension_flags or {"x": True, "y": True, "z": True}

    def __str__(self):
        return f"{self.product.name} - {self.name}"


class ConfigurationOption(models.Model):
    step = models.ForeignKey(
        "ConfigurationStep",
        on_delete=models.CASCADE,
        related_name="options",
        help_text="Etap, do którego należy ta opcja."
    )
    name = models.CharField(max_length=255, help_text="Nazwa opcji konfiguracji.")
    img = models.ImageField(upload_to="configuration_options/", blank=True, help_text="Obraz reprezentujący opcję.")
    description = models.TextField(blank=True, help_text="Opis opcji.")
    margin = models.DecimalField(max_digits=4, decimal_places=2, default=0.2, help_text="Marża dla opcji.")
    # Wymiary
    x = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, help_text="Wymiar X.")
    y = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, help_text="Wymiar Y.")
    z = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, help_text="Wymiar Z.")
    cost = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, help_text="Koszt")
    show_x = models.BooleanField(default=False)
    show_y = models.BooleanField(default=False)
    show_z = models.BooleanField(default=False)
    calculate_m2 = models.BooleanField(default=False, help_text="Czy obliczać powierzchnię M².")

    # Następny etap
    next_step = models.ForeignKey(
        "ConfigurationStep",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="triggered_by_options",
        help_text="Etap, który następuje po wybraniu tej opcji."
    )
    financial_record = models.OneToOneField(
        FinancialRecord,
        on_delete=models.CASCADE,
        related_name="configuration_option",
        null=True,
        blank=True,
        help_text="Powiązany rekord finansowy."
    )

    # Zależności od innej opcji
    dependencies = models.ManyToManyField(
        "self",
        symmetrical=False,
        blank=True,
        related_name="dependent_on",
        help_text="Opcje, od których zależy ta opcja"
    )
    configuration_option_id = models.IntegerField(blank=True, null=True)

    class Meta:
        verbose_name = "Opcja konfiguracji"
        verbose_name_plural = "Opcje konfiguracji"

    def __str__(self):
        return f"{self.step.name} - {self.name}"


    def save(self, *args, **kwargs):
        """
        Ensure the FinancialRecord is created before saving the ConfigurationOption.
        """
        is_new_instance = self.pk is None  # Check if this is a new instance

        # Save the instance first to ensure it has a primary key
        super().save(*args, **kwargs)

        if is_new_instance or not self.financial_record:
            # Create a FinancialRecord if it doesn't exist
            financial_record = FinancialRecord.objects.create(
                component_type=ContentType.objects.get_for_model(self),
                component_id=self.pk,
                cost=self.cost,
                margin=self.margin
            )
            self.financial_record = financial_record
            self.save(update_fields=['financial_record'])

    def get_hierarchical_dependencies(self):
        """
        Buduje łańcuch zależności w postaci: "Opcja A -> Opcja B -> Opcja C"
        Zakładamy, że zależność jest jednoznaczna (pierwsza zależność, jeśli jest więcej).
        """
        hierarchy = []
        current = self
        visited = set()
        while current and current.id not in visited:
            visited.add(current.id)
            hierarchy.append(current.name)
            # Jeśli mamy wiele zależności, wybieramy pierwszą
            deps = current.dependencies.all()
            if deps.exists():
                current = deps.first()
            else:
                break
        return " -> ".join(reversed(hierarchy)) if hierarchy else "-"


@receiver(post_save, sender=ConfigurationStep)
def assign_next_steps(sender, instance, **kwargs):
    steps = ConfigurationStep.objects.filter(product=instance.product).order_by('order')

    for i, step in enumerate(steps):
        if i + 1 < len(steps):  # Ensure there is a next step
            next_step = steps[i + 1]
            ConfigurationOption.objects.filter(step=step, next_step__isnull=True).update(next_step=next_step)
        else:
            ConfigurationOption.objects.filter(step=step, next_step__isnull=True).update(next_step=None)

@receiver(post_save, sender=ConfigurationStep)
def create_product_financial(sender, instance, created, **kwargs):
    if created:
        product = instance.product
        if not ProductFinancial.objects.filter(product=product).exists():
            # Tworzymy FinancialRecord dla produktu, jeśli nie istnieje
            financial_record = FinancialRecord.objects.create(
                component_type=ContentType.objects.get_for_model(product),
                component_id=product.pk,
                cost=product.base_price,
                margin=0.4  # Domyślna marża 40%
            )
            ProductFinancial.objects.create(product=product, financial_record=financial_record)

class ProductTypeConfig(models.Model):
    product = models.OneToOneField(
        ConfiguratorProduct,
        on_delete=models.CASCADE,
        related_name='type_config',  # np.
        help_text="Konfiguracja JSON przypisana do konkretnego produktu konfiguratora."
    )
    config = JSONField(default=dict, help_text="Configuration JSON.")