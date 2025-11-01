# configurator_orders/admin.py
from django.contrib import admin
from django.utils.html import format_html

from .models import ConfiguratorOrder, SelectedOption, OrderStatus


# Inlines
class SelectedOptionInline(admin.TabularInline):
    """
    Pokazuje wybrane opcje (ConfigurationOption) w ramach danego zamówienia.
    """
    model = SelectedOption
    extra = 0
    fields = ('option', 'option_name', 'option_description')
    readonly_fields = ('option_name', 'option_description')

    def option_name(self, obj):
        return obj.option.name

    option_name.short_description = "Nazwa opcji"

    def option_description(self, obj):
        return obj.option.description

    option_description.short_description = "Opis opcji"


@admin.register(OrderStatus)
class OrderStatusAdmin(admin.ModelAdmin):
    """
    Admin dla modelu OrderStatus (np. "Pending", "In Production", "Completed" itp.).
    """
    list_display = ('id', 'status')
    search_fields = ('status',)
    ordering = ('status',)


@admin.register(ConfiguratorOrder)
class ConfiguratorOrderAdmin(admin.ModelAdmin):
    """
    Admin dla modelu zamówienia konfiguracyjnego.
    """
    list_display = (
        'id',
        'product',
        'total_price_netto',
        'total_price_brutto',
        'created_at',
        'serial_number',
        'barcode_preview',
    )
    list_filter = ('created_at', 'product',)
    search_fields = ('id', 'product__name', 'serial_number')

    # Pola, których nie można edytować w adminie
    readonly_fields = (
        'created_at',
        'serial_number',
        'barcode_image',
        'barcode_preview',
        'total_price_netto',
        'total_price_brutto',
    )

    # Jeśli chcesz włączyć autouzupełnianie dla pola 'product',
    # upewnij się, że w adminie modelu ConfiguratorProduct jest 'search_fields'.
    autocomplete_fields = ('product',)

    # Inlines – wpinamy SelectedOptionInline
    inlines = [SelectedOptionInline]

    fieldsets = (
        ("Podstawowe informacje", {
            'fields': (
                'product',
                'dimensions',
            )
        }),
        ("Podsumowanie", {
            'fields': (
                'total_price_netto',
                'total_price_brutto',
            )
        }),
        ("Dane generowane automatycznie", {
            'fields': (
                'serial_number',
                'barcode_image',
                'barcode_preview',
                'created_at',
            )
        }),
    )

    def barcode_preview(self, obj):
        """
        Podgląd kodu kreskowego w adminie – miniaturka, jeśli istnieje.
        """
        if obj.barcode_image:
            # Wyświetlamy niewielki podgląd
            return format_html(
                '<img src="{}" width="150" style="border: 1px solid #ccc;" />',
                obj.barcode_image.url
            )
        return "Brak"

    barcode_preview.short_description = "Podgląd kodu kreskowego"

    def has_add_permission(self, request):
        """
        Przykładowo: zabraniaj tworzenia zamówień z poziomu Admina;
        mogą one powstawać wyłącznie w procesie aplikacji (np. przez API).
        """
        return False

    def get_queryset(self, request):
        """
        Jeśli nie masz pola 'status' w ConfiguratorOrder, usuń 'status' z select_related.
        """
        qs = super().get_queryset(request)
        return qs.select_related('product')


@admin.register(SelectedOption)
class SelectedOptionAdmin(admin.ModelAdmin):
    """
    Admin do przeglądania poszczególnych wybranych opcji w zamówieniach.
    """
    list_display = ('id', 'order_id', 'option_id', 'option_name')
    search_fields = ('order__serial_number', 'option__name')
    list_filter = ('order__product',)

    # Przydaje się, jeśli chcemy np. odfiltrowywać po 'order__product'
    # lub mieć wgląd w zamówienie i wybraną opcję

    def order_id(self, obj):
        return f"Order #{obj.order.id}"

    order_id.short_description = "Zamówienie"

    def option_id(self, obj):
        return f"Option #{obj.option.id}"

    option_id.short_description = "Opcja ID"

    def option_name(self, obj):
        return obj.option.name

    option_name.short_description = "Nazwa opcji"
