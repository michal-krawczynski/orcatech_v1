from django.contrib import admin
from .models import Reason

@admin.register(Reason)
class ReasonAdmin(admin.ModelAdmin):
    list_display = ('title',)
    search_fields = ('title', 'description')
    list_filter = ('title',)
