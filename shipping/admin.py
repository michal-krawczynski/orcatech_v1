from django.contrib import admin
from .models import ShippingMethod, ShippingRate, ParcelLocker


@admin.register(ShippingMethod)
class ShippingMethodAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "provider", "base_price", "is_active", "estimated_delivery_time", "max_weight")
    search_fields = ("name", "provider")
    list_filter = ("provider", "is_active")


@admin.register(ShippingRate)
class ShippingRateAdmin(admin.ModelAdmin):
    list_display = ("shipping_method", "weight_from", "weight_to", "price")
    list_filter = ("shipping_method",)


@admin.register(ParcelLocker)
class ParcelLockerAdmin(admin.ModelAdmin):
    list_display = ("external_id", "name", "city", "postal_code", "is_active")
    search_fields = ("external_id", "name", "city", "postal_code")
    list_filter = ("is_active", "city")
