from django.contrib import admin
from mptt.admin import DraggableMPTTAdmin

from .models import (
    Category,
    Product,
    ProductImage,
    ProductSpec,
    Stock,
    CategorySpecDefinition,
)


@admin.register(Category)
class CategoryAdmin(DraggableMPTTAdmin):
    mptt_indent_field = 'name'
    list_display = ('tree_actions', 'indented_title', 'name', 'group')
    list_display_links = ('indented_title',)
    search_fields = ('name', 'group')


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


class ProductSpecInline(admin.TabularInline):
    model = ProductSpec
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'price_gross', 'sales_count', 'rating')
    search_fields = ('name', 'ean', 'configurator_code')
    list_filter = ('is_promo', 'vat_rate')
    inlines = [ProductImageInline, ProductSpecInline]



@admin.register(Stock)
class StockAdmin(admin.ModelAdmin):
    list_display = ('product', 'delivery_number', 'serial_number', 'quantity', 'created_at')
    search_fields = ('product__name', 'serial_number')
    list_filter = ('delivery_number',)



@admin.register(CategorySpecDefinition)
class CategorySpecDefinitionAdmin(admin.ModelAdmin):
    list_display = ('category', 'spec_key')
    search_fields = ('category__name', 'spec_key')

