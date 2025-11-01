from django.contrib import admin
from .models import Cart, CartItem, Customer, Address


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ("first_name", "last_name", "email", "city", "postal_code", "country")
    search_fields = ("first_name", "last_name", "email", "city", "postal_code")
    list_filter = ("country",)


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "type_of_client", "company_name", "nip", "created_at")
    search_fields = ("user__email", "company_name", "nip")
    list_filter = ("type_of_client",)
    autocomplete_fields = ("address", "user")


class CartItemInline(admin.TabularInline):
    model = CartItem
    extra = 0
    autocomplete_fields = ("product",)
    readonly_fields = ("price_net", "price_gross")

    def price_net(self, obj):
        return obj.price_net

    def price_gross(self, obj):
        return obj.price_gross


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "session_key", "total_net_price", "total_gross_price", "total_vat", "created_at")
    search_fields = ("user__email", "session_key")
    inlines = [CartItemInline]
    readonly_fields = ("total_net_price", "total_gross_price", "total_vat")


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ("id", "cart", "product", "quantity", "configurator_order_id", "price_net", "price_gross")
    search_fields = ("product__name", "configurator_order_id")
    autocomplete_fields = ("cart", "product")
    list_filter = ("cart__user",)

    readonly_fields = ("price_net", "price_gross")

    def price_net(self, obj):
        return obj.price_net

    def price_gross(self, obj):
        return obj.price_gross
