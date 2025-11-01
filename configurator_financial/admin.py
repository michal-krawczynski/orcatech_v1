# financial/admin.py (lub inna lokalizacja, byle w INSTALLED_APPS)
from django.contrib import admin
from .models import FinancialRecord, ProductFinancial


@admin.register(FinancialRecord)
class FinancialRecordAdmin(admin.ModelAdmin):
    """
    Admin dla modelu FinancialRecord, przechowującego dane finansowe o danym komponencie.
    """
    list_display = (
        'id',
        'component_type',
        'component_id',
        'name',
        'cost',
        'margin',
        'vat_rate',
        'net_price',
        'gross_price',
    )
    search_fields = ('name', 'component_id')
    list_filter = ('component_type', 'margin', 'vat_rate')
    readonly_fields = ('net_price', 'gross_price')

    fieldsets = (
        (None, {
            'fields': (
                'component_type',
                'component_id',
                'name',
            )
        }),
        ("Wartości finansowe", {
            'fields': (
                'cost',
                'margin',
                'vat_rate',
                'net_price',
                'gross_price',
            )
        }),
    )


@admin.register(ProductFinancial)
class ProductFinancialAdmin(admin.ModelAdmin):
    """
    Admin dla modelu ProductFinancial, który łączy produkt z wieloma FinancialRecord.
    """
    list_display = ('id', 'product', 'average_margin_display')
    search_fields = ('product__name',)

    # Pozwala łatwo wybierać/dodawać wiele FinancialRecord
    filter_horizontal = ('financial_records',)

    fieldsets = (
        (None, {
            'fields': (
                'product',
                'financial_records',
            )
        }),
    )

    def average_margin_display(self, obj):
        """
        Prezentacja wyliczonej średniej marży w % (lub '0.00%' gdy brak recordów).
        """
        avg_m = obj.average_margin() or 0
        return f"{avg_m * 100:.2f}%"

    average_margin_display.short_description = "Średnia marża"
