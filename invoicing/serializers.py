from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from rest_framework import serializers

from stores.models import Store
from .models import Company, Client, Invoice, InvoiceItem, Payment, KsefSubmission
from .utils import generate_invoice_number


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        # zwracamy wszystko, ale część pól jest write-protected
        fields = "__all__"
        read_only_fields = (
            "id",
            "owner",  # ustawiane w perform_create
            "store",  # 1-do-1 ze Store; user nie powinien zmieniać
            "sequence",  # auto-inkrement wewn. numeracji
            "created",
            "modified",
        )


class ClientSerializer(serializers.ModelSerializer):
    is_company = serializers.BooleanField(required=False, default=True)

    company = serializers.PrimaryKeyRelatedField(
        queryset=Company.objects.none(),
        required=False,
        allow_null=True
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.context["request"].user
        self.fields["company"].queryset = Company.objects.filter(
            store__owner=user
        )

    class Meta:
        model = Client
        fields = "__all__"
        read_only_fields = ("id", "created", "modified")


class CompanySlimSerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ("id", "name", "tax_id", "street", "zip", "city",
                  "bank_account")


class StoreWithCompanySerializer(serializers.ModelSerializer):
    company = CompanySlimSerializer(read_only=True)  # ← bez „source=…”, dodaj read_only

    class Meta:
        model = Store
        fields = (
            "id",
            "name",
            "email",
            "phone_number",
            "tax_id",
            "company",
        )


class InvoiceItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceItem
        exclude = ("invoice",)


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        exclude = ("invoice",)


class KsefSubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = KsefSubmission
        exclude = ("xml_payload",)


class InvoiceSerializer(serializers.ModelSerializer):
    items = InvoiceItemSerializer(many=True)
    payments = PaymentSerializer(many=True, read_only=True)
    ksef_submission = KsefSubmissionSerializer(read_only=True)

    # FK do Company (filtr uzupełniamy w __init__)
    company = serializers.PrimaryKeyRelatedField(queryset=Company.objects.none())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.context["request"].user
        self.fields["company"].queryset = Company.objects.filter(store__owner=user)

    class Meta:
        model = Invoice
        fields = "__all__"
        read_only_fields = (
            "id", "number", "total_net", "total_vat",
            "created", "modified"
        )

    # ------------- WALIDACJA GŁÓWNA -------------
    def validate(self, data):
        client: Client = data["client"]

        if client.vat_id == "" and client.name.isupper():  # albo inny warunek
            raise ValidationError("Klient firmowy musi posiadać NIP.")

        if client.is_company and not client.vat_id:
            raise ValidationError("Klient będący firmą musi posiadać NIP / VAT-UE.")

        if data["date_sale"] < data["date_issue"]:
            raise ValidationError({"date_sale": "Data sprzedaży nie może być wcześniejsza niż data wystawienia."})

        if not data["items"]:
            raise ValidationError({"items": "Faktura musi zawierać co najmniej jedną pozycję."})

        return data

    # ------------- CREATE -------------
    @transaction.atomic
    def create(self, validated_data):
        items_data = validated_data.pop("items")

        # 1. policz kwoty
        total_net = sum(
            Decimal(item["qty"]) * Decimal(item["unit_net"])
            for item in items_data
        )
        total_vat = sum(
            Decimal(item["qty"]) * Decimal(item["unit_net"]) * (Decimal(item["vat_rate"]) / 100)
            for item in items_data
        )

        # 2. numer i kwoty
        if not validated_data.get("number"):
            validated_data["number"] = generate_invoice_number(validated_data["company"])
        validated_data["total_net"] = total_net.quantize(Decimal("0.01"))
        validated_data["total_vat"] = total_vat.quantize(Decimal("0.01"))

        # 3. zapis faktury
        invoice = Invoice.objects.create(**validated_data)

        # 4. zapis pozycji
        for item in items_data:
            InvoiceItem.objects.create(invoice=invoice, **item)

        return invoice

    # ------------- UPDATE (opcjonalnie, gdy edycja jest dozwolona) -------------
    @transaction.atomic
    def update(self, instance, validated_data):
        items_data = validated_data.pop("items", None)

        # zaktualizuj proste pola
        for field, value in validated_data.items():
            setattr(instance, field, value)

        if items_data is not None:
            # prosta strategia: usuń stare → dodaj nowe
            instance.items.all().delete()
            for item in items_data:
                InvoiceItem.objects.create(invoice=instance, **item)

            # ponowne przeliczenie kwot
            total_net = sum(Decimal(i["qty"]) * Decimal(i["unit_net"]) for i in items_data)
            total_vat = sum(
                Decimal(i["qty"]) * Decimal(i["unit_net"]) * (Decimal(i["vat_rate"]) / 100)
                for i in items_data
            )
            instance.total_net = total_net.quantize(Decimal("0.01"))
            instance.total_vat = total_vat.quantize(Decimal("0.01"))

        instance.save()
        return instance


class ClientSlimSerializer(serializers.ModelSerializer):
    class Meta:
        model = Client
        fields = ("id", "name", "vat_id", "email", "phone",
                  "street", "zip", "city", "country")
