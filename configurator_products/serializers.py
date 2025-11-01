from rest_framework import serializers
from configurator_financial.models import FinancialRecord
from stores.serializers import ConfiguratorStoreSerializer
from .models import ConfiguratorProduct, ConfigurationStep, ConfigurationOption

class FinancialRecordSimpleSerializer(serializers.ModelSerializer):
    class Meta:
        model = FinancialRecord
        fields = ['net_price', 'gross_price']  # usunięto vat_rate

class ConfigurationOptionSerializer(serializers.ModelSerializer):
    financial_record = FinancialRecordSimpleSerializer(read_only=True)
    hierarchical_name = serializers.SerializerMethodField()

    class Meta:
        model = ConfigurationOption
        fields = [
            'id', 'name', 'img', 'description',
            'x', 'y', 'z', 'next_step',
            'financial_record', 'hierarchical_name'
        ]

    def get_hierarchical_name(self, obj):
        return obj.get_hierarchical_dependencies()

class ConfigurationStepSerializer(serializers.ModelSerializer):
    options = ConfigurationOptionSerializer(many=True, read_only=True)

    class Meta:
        model = ConfigurationStep
        fields = ['id', 'name', 'order', 'options']

class ConfiguratorProductSerializer(serializers.ModelSerializer):
    configuration_steps = ConfigurationStepSerializer(many=True, read_only=True)
    store = ConfiguratorStoreSerializer(read_only=True)

    class Meta:
        model = ConfiguratorProduct
        fields = ['id', 'name', 'description', 'store', 'base_price', 'img', 'configuration_steps']

class ConfiguratorProductBaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConfiguratorProduct
        fields = ['id', 'name', 'description', 'base_price', 'img']

class ConfigurationNextOptionSerializer(serializers.ModelSerializer):
    step_name = serializers.CharField(source='step.name', read_only=True)
    next_step_id = serializers.IntegerField(source='next_step.id', read_only=True)
    next_step_name = serializers.CharField(source='next_step.name', read_only=True)
    dependencies = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    img_url = serializers.SerializerMethodField()
    hierarchical_name = serializers.SerializerMethodField()

    class Meta:
        model = ConfigurationOption
        fields = [
            'id', 'name', 'description', 'img_url',
            'cost', 'margin', 'x', 'y', 'z',
            'step', 'step_name', 'next_step_id', 'next_step_name',
            'dependencies', 'hierarchical_name'
        ]

    def get_img_url(self, obj):
        request = self.context.get('request')
        if obj.img and request:
            return request.build_absolute_uri(obj.img.url)
        return None

    def get_hierarchical_name(self, obj):
        hierarchy = []
        current_option = obj
        while current_option:
            hierarchy.append(current_option.name)
            dependencies = current_option.dependencies.all()
            if dependencies.exists():
                current_option = dependencies.first()
            else:
                break
        hierarchy.reverse()
        return " -> ".join(hierarchy)

class ConfiguratorProductDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConfiguratorProduct
        fields = ['id', 'name', 'description', 'store', 'base_price', 'img']
