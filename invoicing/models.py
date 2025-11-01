import uuid
from django.db import models
from django.conf import settings
from django.db.models import PROTECT

from stores.models import Store


class TimeStampedUUIDModel(models.Model):
    """Bazowy mixin z UUID PK + znacznikami czasu."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AddressMixin(models.Model):
    street = models.CharField(max_length=120)
    zip = models.CharField(max_length=10)
    city = models.CharField(max_length=80)
    country = models.CharField(max_length=2, default="PL")

    class Meta:
        abstract = True


class Company(TimeStampedUUIDModel, AddressMixin):
    """Dane Twojej firmy / sklepu (multi-tenant)."""
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="companies"
    )
    store = models.OneToOneField(
        Store,
        on_delete=PROTECT,
        related_name="company",
        null=True, blank=True,  # pozwól utworzyć firmę zanim powstanie Store
        help_text="Powiązany sklep (jeśli istnieje)"
    )
    name = models.CharField(max_length=150)
    bank_account = models.CharField(max_length=34, blank=True)
    tax_id = models.CharField("NIP", max_length=10)
    settings = models.JSONField(default=dict, blank=True)  # numeracja, logo itp.
    sequence = models.PositiveIntegerField(default=0, help_text="ostatni użyty numer")
    def __str__(self):
        return self.name


class Client(TimeStampedUUIDModel):
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="clients"
    )
    is_company = models.BooleanField(default=True, verbose_name="Czy klient to firma?")
    name = models.CharField(max_length=150)
    vat_id = models.CharField("NIP / VAT UE", max_length=20, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    street = models.CharField("Ulica", max_length=150, blank=True)
    zip = models.CharField("Kod pocztowy", max_length=10, blank=True)
    city = models.CharField("Miasto", max_length=100, blank=True)
    country = models.CharField("Kraj", max_length=100, default="PL", blank=True)

    def __str__(self):
        return self.name


class Invoice(TimeStampedUUIDModel):
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="invoices"
    )
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="invoices")
    number = models.CharField(max_length=40, unique=True)
    date_issue = models.DateField()
    date_sale = models.DateField()
    total_net = models.DecimalField(max_digits=12, decimal_places=2)
    total_vat = models.DecimalField(max_digits=12, decimal_places=2)
    meta = models.JSONField(default=dict, blank=True)  # dowolne dodatkowe pola

    class Meta:
        ordering = ["-date_issue"]

    def __str__(self):
        return self.number


class InvoiceItem(TimeStampedUUIDModel):
    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE, related_name="items"
    )
    description = models.CharField(max_length=200)
    qty = models.PositiveIntegerField(default=1)
    unit_net = models.DecimalField(max_digits=12, decimal_places=2)
    vat_rate = models.DecimalField(max_digits=4, decimal_places=2)  # np. 23.00

    @property
    def line_net(self):
        return self.qty * self.unit_net

    @property
    def line_vat(self):
        return self.line_net * (self.vat_rate / 100)


class Payment(TimeStampedUUIDModel):
    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE, related_name="payments"
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    date_paid = models.DateField()
    method = models.CharField(max_length=30)

    class Meta:
        verbose_name = "payment"
        verbose_name_plural = "payments"


class KsefSubmission(TimeStampedUUIDModel):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SENT = "SENT", "Sent"
        ACCEPTED = "ACCEPTED", "Accepted"
        REJECTED = "REJECTED", "Rejected"

    invoice = models.OneToOneField(
        Invoice, on_delete=models.CASCADE, related_name="ksef_submission"
    )
    ksef_reference = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    xml_payload = models.TextField()

    def __str__(self):
        return f"KSeF {self.invoice.number} [{self.status}]"
