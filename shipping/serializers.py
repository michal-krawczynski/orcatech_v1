from rest_framework import serializers
from .models import ShippingMethod, ShippingRate, ParcelLocker


class ShippingMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShippingMethod
        fields = ('id', 'name', 'provider', 'base_price', 'estimated_delivery_time')


class ShippingRateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShippingRate
        fields = ('id', 'shipping_method', 'weight_from', 'weight_to', 'price')


class ParcelLockerSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParcelLocker
        fields = (
            'id', 'external_id', 'name', 'address', 'postal_code', 'city',
            'latitude', 'longitude'
        )
