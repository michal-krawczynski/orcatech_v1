from django.contrib import admin
from .models import Store, StoreAddress, StoreWebsite, StorePerson, StoreBankAccount


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "owner", "email", "phone_number", "created_at", "tpay_recipient_account")
    search_fields = ("name", "owner__email", "email")
    list_filter = ("legal_form", "notify_by_email", "merchant_api_consent")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(StoreAddress)
class StoreAddressAdmin(admin.ModelAdmin):
    list_display = ("store", "type", "city", "street", "house_number", "room_number", "zip", "country_code")
    search_fields = ("city", "street", "zip")


@admin.register(StoreWebsite)
class StoreWebsiteAdmin(admin.ModelAdmin):
    list_display = ("store", "name", "friendly_name", "url", "type")
    search_fields = ("name", "friendly_name", "url")


@admin.register(StorePerson)
class StorePersonAdmin(admin.ModelAdmin):
    list_display = ("store", "first_name", "last_name", "email", "role")
    search_fields = ("first_name", "last_name", "email")


@admin.register(StoreBankAccount)
class StoreBankAccountAdmin(admin.ModelAdmin):
    list_display = ("store", "account_no", "bank_name", "owner_name", "currency", "account_type")
    search_fields = ("account_no", "bank_name", "owner_name")
