from django.contrib import admin
from .models import ProductInquiryThread, ProductInquiryMessage


@admin.register(ProductInquiryThread)
class ProductInquiryThreadAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'product',
        'buyer',
        'seller',
        'status',
        'created_at',
        'closed_at',
    )
    list_filter = ('status', 'created_at', 'closed_at')
    search_fields = (
        'product__name',
        'buyer__email',
        'seller__name',
        'seller__owner__email',
    )
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)


@admin.register(ProductInquiryMessage)
class ProductInquiryMessageAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'thread',
        'author',
        'short_body',
        'is_read',
        'created_at',
    )
    list_filter = ('is_read', 'created_at')
    search_fields = (
        'thread__product__name',
        'author__email',
        'body',
    )
    autocomplete_fields = ('thread', 'author')
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)

    def short_body(self, obj):
        return (obj.body[:50] + '…') if len(obj.body) > 50 else obj.body
    short_body.short_description = 'Wiadomość'
