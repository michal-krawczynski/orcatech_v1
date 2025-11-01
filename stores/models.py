import logging
from django.db import models
from django.conf import settings
from django.core.validators import RegexValidator
from django.utils.text import slugify
from rest_framework.exceptions import ValidationError
from stdnum.pl import nip as pl_nip
from .choices import LegalForm, AddressType, WebsiteType, PersonRole, BankAccountType

logger = logging.getLogger(__name__)

# ===== Validators =====
hex_validator = RegexValidator(r'^#(?:[0-9a-fA-F]{3}){1,2}$', 'Wprowadź kolor w formacie #RRGGBB')
iban_validator = RegexValidator(r'^[A-Z]{2}[0-9A-Z]{13,32}$', 'Nieprawidłowy IBAN')


def validate_pl_nip(value):
    if not pl_nip.is_valid(value):
        raise ValidationError("Nieprawidłowy NIP")


# ===== Modele =====

class Store(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL,
                                 on_delete=models.CASCADE,
                                 related_name='store')
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)

    # branding
    logo = models.ImageField(upload_to='store_logos/', null=True, blank=True)
    banner = models.ImageField(upload_to='store_banners/', null=True, blank=True)
    primary_color = models.CharField(max_length=7, blank=True, validators=[hex_validator])
    font_type = models.CharField(max_length=100, blank=True)
    font_color = models.CharField(max_length=7, blank=True, validators=[hex_validator])
    button_color = models.CharField(max_length=7, blank=True, validators=[hex_validator])

    email = models.EmailField(help_text="Główny email sklepu")
    phone_number = models.CharField(max_length=20, blank=True)
    phone_country = models.CharField(max_length=2, default="PL")
    regon = models.CharField(max_length=14, blank=True)
    krs = models.CharField(max_length=20, blank=True)
    legal_form = models.IntegerField(choices=LegalForm.choices, default=LegalForm.SOLE_TRADER)
    category_id = models.JSONField(default=dict)
    notify_by_email = models.BooleanField(default=True)
    merchant_api_consent = models.BooleanField(default=True)
    offer_code = models.CharField(max_length=5, default="ID104", blank=True)

    location = models.CharField(max_length=255, blank=True)
    slug = models.SlugField(max_length=255, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    # ===== płatności Tpay =====
    bank_account_number = models.CharField(
        max_length=64,
        validators=[iban_validator],
        help_text="Numer IBAN dla wypłat z Tpay",
    )
    tax_id = models.CharField(
        max_length=10,
        validators=[validate_pl_nip],
        help_text="NIP firmy (10 cyfr)",
    )
    tpay_recipient_account = models.CharField(
        max_length=64,
        blank=True,
        null=True,
        help_text="ID subkonta zwrócone przez Tpay",
    )
    tpay_account_id = models.CharField(
        max_length=64, blank=True, null=True,
        help_text="Pełne konto marketplace (jeśli kiedyś je utworzysz)",
    )

    class Meta:
        index_together = (('owner', 'slug'),)
        unique_together = (("owner",),)

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name, allow_unicode=True)
            slug = base
            i = 1
            while Store.objects.filter(slug__iexact=slug).exists():
                slug = f"{base}-{i}"
                i += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def ensure_tpay_account(self):
        if self.tpay_recipient_account:
            return self.tpay_recipient_account

        from orders.services import TpayClient
        client = TpayClient()

        try:
            acc = client.create_subaccount(
                name=self.name,
                recipient_account=self.bank_account_number,
                email=self.owner.email,
                nip=self.tax_id,
            )
        except Exception as e:
            logger.exception("Tpay subaccount error: %s", e)
            raise

        self.tpay_recipient_account = acc
        self.save(update_fields=['tpay_recipient_account'])
        return acc

    def __str__(self):
        return self.name


class StoreAddress(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="addresses")
    type = models.IntegerField(choices=AddressType.choices, default=AddressType.BUSINESS)
    city = models.CharField(max_length=100)
    zip = models.CharField(max_length=10)
    street = models.CharField(max_length=255)
    house_number = models.CharField(max_length=20, blank=True)
    room_number = models.CharField(max_length=20, blank=True)
    country_code = models.CharField(max_length=2, default="PL")

    class Meta:
        verbose_name = "Adres"
        verbose_name_plural = "Adresy"


class StoreWebsite(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="websites")
    name = models.CharField(max_length=200)
    friendly_name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    url = models.URLField()
    type = models.IntegerField(choices=WebsiteType.choices, default=WebsiteType.MAIN)

    class Meta:
        verbose_name = "Strona WWW"
        verbose_name_plural = "Strony WWW"


class StorePerson(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="people")
    email = models.EmailField()
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=32)
    phone_country = models.CharField(max_length=2, default="PL")
    role = models.IntegerField(choices=PersonRole.choices, default=PersonRole.OWNER)


class StoreBankAccount(models.Model):
    store = models.OneToOneField(Store, on_delete=models.CASCADE, related_name="bank")
    account_no = models.CharField(max_length=34, validators=[iban_validator])
    bank_name = models.CharField(max_length=120)
    owner_name = models.CharField(max_length=120)
    owner_address = models.CharField(max_length=255)
    currency = models.CharField(max_length=3, default="PLN")
    country_code = models.CharField(max_length=2, default="PL")
    account_type = models.IntegerField(choices=BankAccountType.choices, default=BankAccountType.COMPANY)
