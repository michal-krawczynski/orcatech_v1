from django.contrib import admin
from .models import Company, Client, Invoice, InvoiceItem, Payment, KsefSubmission


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "store", "tax_id", "city")
    list_filter  = ("city", "store")
    search_fields = ("name", "tax_id", "owner__email", "store__slug")


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display  = ("name", "company", "vat_id", "email", "phone")
    list_filter   = ("company__store",)
    search_fields = ("name", "vat_id", "email")
    autocomplete_fields = ("company",)


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0
    fields = ("description", "qty", "unit_net", "vat_rate", "line_net", "line_vat")
    readonly_fields = ("line_net", "line_vat")

    def line_net(self, obj):
        return obj.line_net
    line_net.short_description = "Netto"

    def line_vat(self, obj):
        return obj.line_vat
    line_vat.short_description = "VAT"


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display  = ("number", "company", "client", "date_issue", "total_net", "status")
    list_filter   = ("company__store", "date_issue")
    date_hierarchy = "date_issue"
    search_fields = ("number", "client__name", "company__name")
    autocomplete_fields = ("company", "client")
    inlines = (InvoiceItemInline, PaymentInline)
    readonly_fields = ("total_net", "total_vat")

    def status(self, obj):
        return getattr(obj.ksef_submission, "status", "—")
    status.short_description = "KSeF"


@admin.register(KsefSubmission)
class KsefSubmissionAdmin(admin.ModelAdmin):
    list_display = ("invoice", "status", "ksef_reference", "created")
    list_filter  = ("status",)
    search_fields = ("invoice__number", "ksef_reference")
    autocomplete_fields = ("invoice",)
