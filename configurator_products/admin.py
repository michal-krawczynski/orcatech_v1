# admin.py
from django.contrib import admin
from django.utils.html import format_html
from .models import (
    ConfiguratorProduct,
    ConfigurationStep,
    ConfigurationOption, ProductTypeConfig,
)

# -------------------------------------------------------------------------
# Inlines
# -------------------------------------------------------------------------
class ConfigurationOptionInline(admin.TabularInline):
    """
    Pozwala na zarządzanie powiązanymi opcjami (ConfigurationOption)
    bezpośrednio z poziomu widoku ConfigurationStep.
    """
    model = ConfigurationOption
    extra = 1
    fk_name = 'step'
    fields = (
        'name',
        'img_preview',
        'description',
        'cost',
        'margin',
        'next_step',
    )
    readonly_fields = ('img_preview',)

    def img_preview(self, obj):
        """
        Zwraca miniaturkę obrazu (o ile istnieje).
        """
        if obj.img:
            return format_html(
                '<img src="{}" width="50" height="50" style="object-fit: cover;" />',
                obj.img.url
            )
        return "Brak"
    img_preview.short_description = "Podgląd"


# -------------------------------------------------------------------------
# Adminy pojedynczych modeli
# -------------------------------------------------------------------------
@admin.register(ConfiguratorProduct)
class ConfiguratorProductAdmin(admin.ModelAdmin):
    """
    Admin dla podstawowego produktu konfigurowalnego.
    """
    list_display = ('id', 'store', 'name', 'base_price', 'img_preview', 'configurator_code')
    search_fields = ('name', 'configurator_code', 'store__name')
    list_filter = ('name',)
    readonly_fields = ('configurator_code', 'img_preview',)

    fieldsets = (
        ("Główne informacje", {
            'fields': (
                'store',
                'name',
                'description',
                'base_price',
                'img',
                'img_preview',
            )
        }),
        ("Kod konfiguratora", {
            'fields': ('configurator_code',)
        }),
    )

    def img_preview(self, obj):
        """
        Jeśli jest przypisany plik graficzny, wyświetla miniaturkę w adminie.
        """
        if obj.img:
            return format_html(
                '<img src="{}" width="80" height="80" style="object-fit: cover;" />',
                obj.img.url
            )
        return "Brak"
    img_preview.short_description = "Podgląd"

    def save_model(self, request, obj, form, change):
        """
        Przykładowa nadpisana metoda - generowanie kodu (configurator_code)
        już jest w modelu, więc niekoniecznie tu musimy coś robić.
        """
        super().save_model(request, obj, form, change)


@admin.register(ConfigurationStep)
class ConfigurationStepAdmin(admin.ModelAdmin):
    """
    Admin dla etapów konfiguracji (ConfigurationStep).
    """
    list_display = (
        'id',
        'product',
        'name',
        'order',
        'options_count'
    )
    list_filter = ('product',)
    search_fields = ('name', 'product__name')
    ordering = ('product', 'order')  # najpierw po produkcie, potem rosnąco po order

    inlines = [ConfigurationOptionInline]

    fieldsets = (
        ("Podstawowe informacje", {
            'fields': (
                'product',
                'name',
                'description',
            )
        }),
        ("Kolejność / zależności", {
            'fields': (
                'order',
                'previous_step',
                'next_step',
            )
        }),
        ("Flagi wymiarów", {
            'fields': ('dimension_flags',),
            'classes': ('collapse',)
        }),
    )

    def options_count(self, obj):
        """
        Zwraca liczbę opcji przypisanych do danego etapu (dla list_display).
        """
        return obj.options.count()
    options_count.short_description = "Liczba opcji"


@admin.register(ConfigurationOption)
class ConfigurationOptionAdmin(admin.ModelAdmin):
    """
    Admin dla pojedynczej opcji konfiguracyjnej.
    """
    list_display = (
        'id',
        'step',
        'name',
        'cost',
        'margin',
        'img_preview',
        'next_step_name',
    )
    search_fields = ('name', 'step__name', 'step__product__name')
    list_filter = ('step__product', 'step__name')
    readonly_fields = ('img_preview',)

    fieldsets = (
        ("Informacje podstawowe", {
            'fields': (
                'step',
                'name',
                'description',
                'img',
                'img_preview',
            )
        }),
        ("Koszty / marża", {
            'fields': (
                'cost',
                'margin',
            )
        }),
        ("Następny krok / zależności", {
            'fields': (
                'next_step',
                'dependencies'
            )
        }),
        ("Wymiary / flagi wyświetlania", {
            'fields': (
                'x',
                'y',
                'z',
                'show_x',
                'show_y',
                'show_z',
                'calculate_m2',
            ),
            'classes': ('collapse',)
        }),
    )

    def img_preview(self, obj):
        if obj.img:
            return format_html(
                '<img src="{}" width="60" height="60" style="object-fit: cover;" />',
                obj.img.url
            )
        return "Brak"
    img_preview.short_description = "Podgląd"

    def next_step_name(self, obj):
        return obj.next_step.name if obj.next_step else "—"
    next_step_name.short_description = "Następny krok"


@admin.register(ProductTypeConfig)
class ProductTypeConfigAdmin(admin.ModelAdmin):
    list_display = ('product', 'config')