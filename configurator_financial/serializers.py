from rest_framework import serializers
from configurator_financial.models import FinancialRecord
from configurator_products.models import ConfiguratorProduct

class FinancialRecordSerializer(serializers.ModelSerializer):
    net_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    gross_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = FinancialRecord
        fields = ['id', 'cost', 'margin', 'vat_rate', 'net_price', 'gross_price', 'name']

class FinancialRecordOptionSerializer(serializers.ModelSerializer):
    net_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    gross_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = FinancialRecord
        fields = ['id','vat_rate', 'net_price', 'gross_price']


class ProductFinancialSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConfiguratorProduct
        fields = ['id', 'name', 'description', 'base_price']
