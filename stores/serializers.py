import logging
from django.db import transaction
from rest_framework import serializers
from .models import (
    Store, StorePerson, StoreAddress, StoreWebsite, StoreBankAccount,
    BankAccountType, PersonRole, WebsiteType, AddressType
)

logger = logging.getLogger(__name__)


class StoreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = ['id', 'owner', 'name', 'description', 'logo', 'created_at']


class ConfiguratorStoreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = ['id', 'name', 'description', 'logo']


class StoreBySlugSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = '__all__'


class AllStoreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = [
            'id', 'name', 'description', 'logo', 'banner',
            'primary_color', 'font_type', 'font_color', 'button_color',
            'location', 'slug', 'created_at'
        ]


# -------- Phone -------- #
class PhoneSerializer(serializers.Serializer):
    phoneNumber = serializers.CharField(max_length=32)
    phoneCountry = serializers.CharField(max_length=2, default="PL")


# -------- Address -------- #
class AddressSerializer(serializers.ModelSerializer):
    zip = serializers.CharField(write_only=True, required=False, allow_blank=True)
    postalCode = serializers.CharField(source='zip', required=True)
    street = serializers.CharField(required=True)
    city = serializers.CharField(required=True)
    houseNumber = serializers.CharField(source='house_number', required=False, allow_blank=True)
    roomNumber = serializers.CharField(source='room_number', required=False, allow_blank=True)
    countryCode = serializers.CharField(source='country_code', required=False)
    type = serializers.ChoiceField(choices=AddressType.choices, default=AddressType.BUSINESS)

    class Meta:
        model = StoreAddress
        fields = ('city', 'postalCode', 'zip', 'street',
                  'houseNumber', 'roomNumber', 'countryCode', 'type')

    def to_internal_value(self, data):
        d = data.copy()
        if 'zip' in d and 'postalCode' not in d:
            d['postalCode'] = d.pop('zip')
        return super().to_internal_value(d)

    def to_representation(self, instance):
        rep = super().to_representation(instance)
        rep.pop('zip', None)
        return rep


# -------- Website -------- #
class WebsiteSerializer(serializers.ModelSerializer):
    friendlyName = serializers.CharField(source='friendly_name')
    type = serializers.ChoiceField(choices=WebsiteType.choices, default=WebsiteType.MAIN)

    class Meta:
        model = StoreWebsite
        fields = ('name', 'friendlyName', 'description', 'url', 'type')


# -------- Person -------- #
class PersonSerializer(serializers.ModelSerializer):
    class Meta:
        model = StorePerson
        fields = ("email", "first_name", "last_name", "phone_number", "phone_country", "role")

    def to_internal_value(self, data):
        d = data.copy()
        d["first_name"] = d.pop("firstName", "")
        d["last_name"] = d.pop("lastName", "")
        phone = d.pop("phone", {})
        if isinstance(phone, dict):
            d["phone_number"] = phone.get("phoneNumber", "")
            d["phone_country"] = phone.get("phoneCountry", "")
        else:
            d["phone_number"] = d.pop("phoneNumber", "")
            d["phone_country"] = d.pop("phoneCountry", "")
        return super().to_internal_value(d)

    def to_representation(self, instance):
        rep = super().to_representation(instance)
        rep["firstName"] = rep.pop("first_name")
        rep["lastName"] = rep.pop("last_name")
        rep["phone"] = {
            "phoneNumber": rep.pop("phone_number"),
            "phoneCountry": rep.pop("phone_country"),
        }
        return rep


# -------- Bank Account -------- #
class BankAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = StoreBankAccount
        fields = (
            "account_no", "bank_name", "owner_name",
            "owner_address", "currency", "country_code", "account_type"
        )

    def to_internal_value(self, data):
        mapping = {
            "accountNo": "account_no",
            "bankName": "bank_name",
            "ownerName": "owner_name",
            "ownerAddress": "owner_address",
            "countryCode": "country_code",
            "accountType": "account_type",
        }
        data = {mapping.get(k, k): v for k, v in data.items()}
        return super().to_internal_value(data)


# -------- Store Create -------- #
class StoreCreateSerializer(serializers.ModelSerializer):
    website = WebsiteSerializer(many=True)
    address = AddressSerializer(many=True)
    person = PersonSerializer(many=True)
    bankAccount = BankAccountSerializer()
    phone = PhoneSerializer()

    class Meta:
        model = Store
        fields = (
            "name", "description", "offer_code", "email", "phone",
            "tax_id", "regon", "krs", "legal_form", "category_id",
            "notify_by_email", "merchant_api_consent",
            "logo", "banner",
            "primary_color", "font_type", "font_color", "button_color",
            "bankAccount", "website", "address", "person"
        )

    def to_internal_value(self, data):
        mapping = {
            "offerCode": "offer_code",
            "taxId": "tax_id",
            "legalForm": "legal_form",
            "categoryId": "category_id",
            "notifyByEmail": "notify_by_email",
            "merchantApiConsent": "merchant_api_consent",
        }
        data = {mapping.get(k, k): v for k, v in data.items()}
        return super().to_internal_value(data)

    @transaction.atomic
    def create(self, validated):
        websites = validated.pop('website', [])
        people = validated.pop("person", [])
        bank_data = validated.pop("bankAccount")
        phone_data = validated.pop("phone", {})
        validated["phone_number"] = phone_data.get("phoneNumber")
        validated["phone_country"] = phone_data.get("phoneCountry")
        validated["owner"] = self.context["request"].user
        addresses = validated.pop('address', [])
        store = Store.objects.create(**validated)
        for w in websites:
            StoreWebsite.objects.create(store=store, **w)
        for a in addresses:
            StoreAddress.objects.create(store=store, **a)
        for p in people:
            StorePerson.objects.create(store=store, **p)
        StoreBankAccount.objects.create(store=store, **bank_data)
        return store












