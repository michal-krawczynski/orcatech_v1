# orders/admin.py
from django.contrib import admin
from .models import (
    Order, OrderItem, PaymentTransaction
)



class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('product', 'quantity', 'price')


class PaymentTransactionInline(admin.TabularInline):
    model = PaymentTransaction
    extra = 0

    # nazwy muszą dokładnie odpowiadać polom modelu!
    readonly_fields = (
        "store",
        "payment_method",
        "amount",
        "status",
        "operation_nr",      # <- poprawiona nazwa
        "created_at",
        "updated_at",
    )

    fields = (
        "store",
        "payment_method",
        "amount",
        "status",
        "operation_nr",      # <- to samo tutaj
        "redirect_url",
    )


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'user', 'status', 'created_at', 'paid_at')
    list_filter = ('status', 'shipping_method',)
    search_fields = ('id', 'customer__user__email', 'user__email', 'tracking_number')
    readonly_fields = ('created_at', 'updated_at', 'paid_at')
    inlines = [OrderItemInline, PaymentTransactionInline]


# Jeśli chcesz mieć też osobno widok OrderItem lub PaymentTransaction:
@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ('order', 'product', 'quantity', 'price', 'total_price')
    list_filter = ('order',)
    search_fields = ('order__id', 'product__name')


@admin.register(PaymentTransaction)
class PaymentTransactionAdmin(admin.ModelAdmin):
    list_display = ('order', 'store', 'payment_method', 'amount', 'status', 'created_at')
    list_filter = ('status', 'payment_method')
    search_fields = ('order__id', 'operation_nr', 'store__name')
